"""Model time ALONE, to compare with the presentation (slide 23: seizure 5 ms, cardiac 90 ms, stroke 16 ms per frame).

"Model alone" = only the call to the saved model (predict_proba), on inputs prepared beforehand from real data:
no feature extraction, no communication between processes. One CPU thread, like the dashboard's helper
processes (OMP_NUM_THREADS=1). Each call is repeated (after 10 warm-up calls); median and 95th percentile.
For context, the same is printed for the steps around the model (features, MediaPipe), clearly labelled.

Run:  python measure_model_time.py
      python measure_model_time.py --video "D:/.../N001_02_NSM_KISS_color.avi"   + MediaPipe per image
Measures only: nothing is changed to match the slide.
"""
import argparse
import os
import sys
import time
import warnings

os.environ.setdefault("OMP_NUM_THREADS", "1")
warnings.filterwarnings("ignore")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402


def bench(fn, n=200, warm=10):
    for _ in range(warm):
        fn()
    out = []
    for _ in range(n):
        t0 = time.perf_counter()
        fn()
        out.append(1000 * (time.perf_counter() - t0))
    return np.median(out), np.percentile(out, 95)


def row(what, includes, ms, slide=""):
    print(f"   {what:44s} {ms[0]:8.2f} {ms[1]:8.2f}   {slide:12s} {includes}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", help="a NeuroFace .avi to time MediaPipe per image (the slide's 16 ms)")
    args = ap.parse_args()
    from pipeline import cardiac_features as cf
    from pipeline import scenarios as SC
    from pipeline import seizure_features as sf
    from pipeline import sources as S
    from pipeline import stroke_features as stf
    from pipeline.detectors import CardiacDetector, SeizureDetector, StrokeDetector

    print(f"{'':47s} {'median':>8s} {'p95':>8s}   {'slide':12s} what is included   (ms, one CPU thread)")

    # ---- cardiac: a real 60-s window (demo VT record, the window ending at the ICU alarm)
    c = CardiacDetector()
    rec = os.path.join(SC.PHYSIONET_DIR, "cinc2015", "v255l")
    if os.path.exists(rec + ".mat"):
        d = S.load_cinc(rec, 240)
        ecg, ppg = d["ecg"][:60 * 250], d["ppg"][:60 * 250]
    else:
        print("   (no CinC record: synthetic 60 s used for the cardiac model)")
        t = np.arange(60 * 250) / 250
        ecg, ppg = np.sin(2 * np.pi * 1.2 * t) ** 21, np.sin(2 * np.pi * 1.2 * t)
    f = cf.record_features(np.c_[ecg, ppg], ["I", "PLETH"], "I")
    x = np.array([[f.get(k, np.nan) for k in c.b["features"]]], float)
    print("Cardiac (Hajer): every 10 s")
    row("model alone: 5 LightGBM, averaged", "predict_proba of the 5 models on 85 prepared numbers",
        bench(lambda: np.mean([m.predict_proba(x)[0, 1] for m in c.b["models"]])), "90 ms")
    row("features (context, not the model)", "record_features on 60 s of ECG + PPG",
        bench(lambda: cf.record_features(np.c_[ecg, ppg], ["I", "PLETH"], "I"), n=30, warm=3))

    # ---- seizure: a real block history (OSDB event, or the healthy volunteer)
    s = SeizureDetector()
    ev, _ = SC._osdb_events()
    if ev:
        acc = S.osdb_stream(next(iter(ev.values())))["acc"]
    else:
        acc = SC._ptt("seizure")["acc"]
    hist = []
    for i in range(30):
        blk = acc[i * 125:(i + 1) * 125]
        ff = sf.accel_features(blk)
        ff["hr"] = 70.0 + i % 5
        hist.append(ff)
    full = sf.causal_features(hist)
    X = pd.DataFrame([full])[s.b["features"]]
    print("Seizure (Ghaya + Kenza): every 5 s")
    row("model alone: HistGradientBoosting", "predict_proba on 8 prepared numbers (1-row DataFrame)",
        bench(lambda: s.b["model"].predict_proba(X)), "5 ms")
    Xa = X.to_numpy(float)
    row("  same, numpy input", "predict_proba on a numpy row (sklearn warns about names, same result)",
        bench(lambda: s.b["model"].predict_proba(Xa)))
    kw = [sf.kenza_window_features(acc[i * 125:(i + 1) * 125], 70.0) for i in range(4)]
    Xt = sf.resume_crise(kw)[s.type_features]
    row("seizure type model alone (Kenza)", "predict_proba on 51 prepared numbers (only during a seizure)",
        bench(lambda: s.type_model.predict_proba(Xt)))
    row("features (context, not the model)", "accel_features + causal_features on 30 blocks",
        bench(lambda: sf.causal_features(hist[:-1] + [dict(sf.accel_features(acc[:125]), hr=70.0)])))

    # ---- stroke: a real clip
    st = StrokeDetector()
    clips = [S.load_clip(n, w) for n, w in S.find_clips(SC.CLIPS_DIR)] if os.path.isdir(SC.CLIPS_DIR) else []
    print("Stroke (Daoussar): once per face + voice clip")
    if not clips:
        print("   (no clips in data/stroke_clips: skipped)")
    else:
        clip = next((c_ for c_ in clips if not c_["healthy"]), clips[0])
        n_img = len(clip["t"])
        ff, _ = stf.face_features_from_landmarks(clip["pts"], clip["blend"], clip["t"])
        xf = np.array([[ff.get(k, np.nan) for k in st.b["face_features"]]], float)
        face = bench(lambda: st.b["face_model"].predict_proba(xf))
        row("face model alone", f"predict_proba once per clip ({clip['label']}, {n_img} images)", face)
        row("  = per image of the clip", f"the line above / {n_img}", (face[0] / n_img, face[1] / n_img))
        if clip.get("audio") is not None and st.b.get("audio_model") is not None:
            fn = stf.f_mfcc if st.b.get("audio_family", "MFCC") == "MFCC" else stf.f_mel
            xa = fn(np.asarray(clip["audio"], float), clip.get("sr", stf.AUDIO_SR))[None]
            row("voice model alone", "predict_proba once per clip on the prepared MFCC numbers",
                bench(lambda: st.b["audio_model"].predict_proba(xa)))
            row("voice features (context)", "MFCC of the voice recording",
                bench(lambda: fn(np.asarray(clip["audio"], float), clip.get("sr", stf.AUDIO_SR)), n=20, warm=2))
        face_feat = bench(lambda: stf.face_features_from_landmarks(clip["pts"], clip["blend"], clip["t"]), n=50)
        row("face features from points (context)", f"align + asymmetry, whole clip ({n_img} images)", face_feat)
        if args.video:
            mediapipe_per_image(args.video, row)
        else:
            print("   MediaPipe face points per image (the slide's '16 ms per frame', Daoussar's notebook cell 35):"
                  " not run in the dashboard (points are extracted beforehand by make_clips.py); use --video to time it")


def mediapipe_per_image(video, row):
    import cv2
    from pipeline import stroke_features as stf
    det = stf._detector(os.path.join("models", "face_landmarker.task"))
    cap = cv2.VideoCapture(video)
    imgs = []
    while len(imgs) < 120:
        ok, fr = cap.read()
        if not ok:
            break
        imgs.append(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
    if not imgs:
        print(f"   (could not read images from {video}: MediaPipe not timed)")
        return
    import mediapipe as mp
    k = [0]

    def one():                                      # same call as landmarks_from_video (make_clips.py)
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=imgs[k[0] % len(imgs)])
        k[0] += 1
        det.detect(img)
    row("MediaPipe face points, per image", f"FaceLandmarker + blendshapes on one video image ({imgs[0].shape[1]}x{imgs[0].shape[0]})",
        bench(one, n=min(100, len(imgs)), warm=5), "16 ms/frame")


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.getcwd())
    from server.preflight import version_message, version_problems
    if version_problems():
        sys.exit("The models need the pinned library versions.\n" + version_message(version_problems()))
    main()
