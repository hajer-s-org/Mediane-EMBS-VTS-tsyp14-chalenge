"""Quality check: plays every scenario at full speed through the same car loop as the dashboard
(same sources, same helper processes, same models, same decision), without a browser and
without waiting, then prints:

  1. the accelerometer format check (OSDB normal block vs healthy-volunteer block)
  2. for each scenario (after its monitoring history): annotated event start, first window over the
     threshold, confirmed alarm, event start -> alarm, confirmation time, slide target, PASS / FAIL,
     false alarms (also those of the monitoring history). All times in signal seconds.
  3. for each alert: the "Why this alert?" top 3 reasons, matched rule, counterfactual, agreement, latency
  4. timing: loop step time and each model's answer time (to show that XAI never slows detection)

Run:  python check_scenarios.py                         all scenarios at full speed
      python check_scenarios.py --realtime --only "Seizure: tonic-clonic"   real time (loop lateness)
      CABINGUARD_XAI=0 python check_scenarios.py        same without the explanation layer
"""
import argparse
import asyncio
import os
import sys
import time
import warnings

import numpy as np

warnings.filterwarnings("ignore")


def accelerometer_check():
    from pipeline import scenarios as SC
    from pipeline import sources as S
    from pipeline.seizure_features import accel_features
    print("\n1. ACCELEROMETER FORMAT (both: magnitude, 25 Hz, milli-g)")
    rows = []
    events, _ = SC._osdb_events()
    for name, ev in events.items():
        normal = [r for r in S.osdb_blocks(ev) if not r[3]][:12]       # blocks before the seizure
        if normal:
            rows.append((f"OSDB event {ev['id']} ({ev.get('subType')}), first normal block", normal[0][1]))
            rows.append((f"OSDB event {ev['id']}, {len(normal)} normal blocks (all values)", np.concatenate([r[1] for r in normal])))
    if not events:
        print("   (no OSDB file in data/: OSDB side not available)")
    for key in ["normal", "cardiac"]:
        p = SC._ptt(key)
        if p is not None:
            rows.append((f"volunteer {SC.PTT_RECORDS[key]}, block at 60-65 s", p["acc"][60 * 25:65 * 25]))
            rows.append((f"volunteer {SC.PTT_RECORDS[key]}, whole recording", p["acc"]))
    print(f"   {'':58s} {'mean':>8s} {'std':>7s} {'min':>7s} {'max':>7s}   acc_std of a 5 s block (median)")
    for label, x in rows:
        blocks = x[:len(x) // 125 * 125].reshape(-1, 125)
        med_std = np.median([accel_features(b)["acc_std"] for b in blocks])
        print(f"   {label:58s} {x.mean():8.1f} {x.std():7.1f} {x.min():7.1f} {x.max():7.1f}   {med_std:6.1f}")


def fmt_t(t):
    return "-" if t is None else f"{t:.0f} s"


def print_xai(results, xai_on):
    print("\n3. WHY THIS ALERT? (explanation of each alert; * = the alert that is the detection)")
    if not xai_on:
        print("   XAI off (CABINGUARD_XAI=0)")
        return
    for r in results:
        if not r["xai"]:
            continue
        print(f"   {r['scenario']}")
        for x in r["xai"]:
            star = "*" if r["detected_at"] is not None and abs(x["t"] - r["detected_at"]) < 1e-6 else " "
            if x["units"] == "probability":
                top = ", ".join(f"{lab} {c:+.2f}" for lab, c, _ in x["top3"])
            else:
                top = ", ".join(f"{lab} ({s}, {'up' if c > 0 else 'down'})" for lab, c, s in x["top3"])
            rules = ", ".join(f"{i} -> {o}" for i, o in x["rules"]) or "no rule holds"
            sub = f" | type {x['sub']['type']} (P(Aura) {100 * x['sub']['p_aura']:.1f}%)" if x["sub"] else ""
            cm = x["compute_ms"]
            print(f"   {star} {x['t']:6.1f} s {x['model']:8s} top 3: {top or '-'}")
            print(f"              rule: {rules} | counterfactual: {x['counterfactual']} | badge: {x['agreement']}{sub}")
            print(f"              latency after the alert: fast {x['fast_ms']} ms, full {x['full_ms']} ms "
                  f"(compute: SHAP {cm['shap']} ms, fast {cm['fast_total']} ms, counterfactual {cm['counterfactual']} ms)")


def print_timing(results, realtime):
    print("\n4. TIMING (ms; p50 / p95 / max)")
    print(f"   {'scenario':36s} {'loop step':>20s} {'loop late':>20s}   model answer time: Cardiac | Seizure | Stroke")
    f = lambda s: "-" if not s else f"{s['p50']:.1f} / {s['p95']:.1f} / {s['max']:.1f}"     # noqa: E731
    for r in results:
        tm = r["timing"]
        models = " | ".join(f(tm["model_ms"][m]) for m in ("Cardiac", "Seizure", "Stroke"))
        print(f"   {r['scenario']:36s} {f(tm['tick_ms']):>20s} {f(tm['late_ms']) if realtime else 'n/a (full speed)':>20s}   {models}")


async def main():
    from pipeline.scenarios import build_scenarios
    from server.car_loop import CarLoop
    from server.model_workers import start_workers
    from server.xai_workers import start_xai

    ap = argparse.ArgumentParser()
    ap.add_argument("--realtime", action="store_true", help="play at the real rate (measures loop lateness)")
    ap.add_argument("--only", nargs="*", help="scenario names to play (default: all)")
    args = ap.parse_args()

    accelerometer_check()
    print("\nLoading data and models ...")
    scenarios = build_scenarios(log=lambda m: print("  ", m))
    if args.only:
        unknown = [n for n in args.only if n not in {s.name for s in scenarios}]
        if unknown:
            sys.exit(f"Unknown scenario name(s): {', '.join(unknown)}\nUse the exact names (with quotes):\n"
                     + "\n".join(f'  "{s.name}"' for s in scenarios))
        scenarios = [s for s in scenarios if s.name in args.only]
    workers, infos = await start_workers()
    for i in infos:
        print(f"   {i['model']:8s} {', '.join(i['files'])} | {i['rule']}")
    xai, xai_info = await start_xai()
    print("   XAI: " + ("off (CABINGUARD_XAI=0)" if xai is None else f"on, explained live: {', '.join(xai_info['explained'])}"))
    errors = []

    async def send(m):
        if m["type"] == "error":
            errors.append(m["text"])
            print("   ERROR:", m["text"])

    loop = CarLoop(scenarios, workers, send, infos, xai=xai, xai_info=xai_info)
    results = []
    print(f"\n2. SCENARIOS (played {'in REAL TIME' if args.realtime else 'at full speed'}, same code as the dashboard)")
    for sc in scenarios:
        t0 = time.perf_counter()
        r = await loop.run(sc, realtime=args.realtime)
        results.append(r)
        print(f"   {sc.name:36s} {sc.history:4.0f} s history + {sc.duration:4.0f} s on screen, played in "
              f"{time.perf_counter() - t0:5.1f} s{'   SIMULATED' if sc.simulated else ''}")
    for w in workers.values():
        w.close()
    if xai is not None:
        xai.close()

    print("\nRESULTS (signal seconds; 0 = start of the visible replay, negative = monitoring history)")
    head = (f"{'scenario':36s} {'history':>7s} {'event':>6s} {'1st over':>8s} {'alarm':>6s} {'event->alarm':>12s} "
            f"{'confirm':>7s} {'target':>7s}  {'result':20s} false alarms")
    print(head + "\n" + "-" * (len(head) + 30))
    f1 = lambda v: "-" if v is None else f"{v:.1f}"          # noqa: E731
    for r in results:
        delay = "-" if r["delay"] is None else f"{r['delay']:+.1f} s"
        tgt = f"{r['target']['seconds']} s" if r["target"] else "-"
        fa = [f"{s} at {a:.0f} s (history)" for a, s in r["history_alarms"]]
        fa += [f"{s} at {a:.0f} s" for a, s in r["other_alarms"]]
        name = r["scenario"] + (" (SIM)" if r["simulated"] else "")
        print(f"{name:36s} {r['history']:6.0f}s {f1(r['event_start']):>6s} {f1(r['first_over']):>8s} "
              f"{f1(r['detected_at']):>6s} {delay:>12s} {f1(r['confirm']):>7s} {tgt:>7s}  {r['verdict']:20s} "
              f"{', '.join(fa) or 'none'}")
    print("\nevent = annotated event start (cardiac: 290 s of the CinC record, the EARLIEST possible onset: the ICU")
    print("alarm is 10 s later); 1st over = first window of the expected model over its threshold after the event start;")
    print("alarm = confirmed alarm; confirm = alarm - 1st over (the rule's own wait); target = slide 23.")
    print("ALARM BEFORE EVENT = the expected alarm was already on at the event start (counted as a false alarm).")
    print("\nPER MODEL: highest probability before / after the event start (threshold), alarm windows / runs")
    thr = {i["model"]: i["threshold"] for i in infos}
    for r in results:
        cells = []
        for m, v in r["models"].items():
            b = "-" if v["max_before"] is None else f"{v['max_before']:.2f}"
            a = "-" if v["max_after"] is None else f"{v['max_after']:.2f}"
            cells.append(f"{m} {b}/{a} (thr {thr[m]:.2f}) {v['alarms']}/{v['runs']}")
        print(f"   {r['scenario']:36s} " + " | ".join(cells))
    print_xai(results, xai is not None)
    print_timing(results, args.realtime)
    if errors:
        print(f"\n{len(errors)} ERROR(S) during the runs (see above).")
        sys.exit(1)


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    from server.preflight import version_message, version_problems
    if version_problems():
        sys.exit("The models need the pinned library versions.\n" + version_message(version_problems()))
    asyncio.run(main())
