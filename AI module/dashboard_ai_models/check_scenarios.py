"""Quality check: plays every scenario at full speed through the same car loop as the dashboard
(same sources, same helper processes, same models, same decision), without a browser and
without waiting, then prints:

  1. the accelerometer format check (OSDB normal block vs healthy-volunteer block)
  2. for each scenario, in both start choices ("At the event" and "25 s before the event"), after its
     monitoring history: annotated event start, first window over the threshold, confirmed alarm,
     Play -> alarm, event start -> alarm, confirmation time, slide target, PASS / FAIL, the unverified
     alarms of the monitoring history and any other alarm. All times in signal seconds.
  3. for each alert: the "Why this alert?" top 3 reasons, matched rule, counterfactual, agreement, latency
  4. timing: loop step time and each model's answer time (to show that XAI never slows detection)
  5. the quality gate: exit code 1 if an expected event is missed, an unexpected alarm stays on screen, or an
     alarm comes before the labelled event (except the ventricular fibrillation scenario, see quality_findings)

Run:  python check_scenarios.py                         all scenarios, both start choices, at full speed
      python check_scenarios.py --start event            one start choice only (event / before)
      python check_scenarios.py --realtime --only "Seizure: tonic-clonic"   real time (loop lateness)
      python check_scenarios.py --fresh                  compute the monitoring histories again (not the saved ones)
      python check_scenarios.py --smoke --json-report r.json   report the quality gate without failing; write the results
      CABINGUARD_XAI=0 python check_scenarios.py        same without the explanation layer
"""
import argparse
import asyncio
import json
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
        if not r["xai"] or r.get("same_as"):
            continue
        print(f"   {r['scenario']} ({r['start_text'].lower()})")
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
    print(f"   {'scenario':36s} {'start':>6s} {'loop step':>20s} {'loop late':>20s}   model answer time: Cardiac | Seizure | Stroke")
    f = lambda s: "-" if not s else f"{s['p50']:.1f} / {s['p95']:.1f} / {s['max']:.1f}"     # noqa: E731
    for r in results:
        if r.get("same_as"):
            continue
        tm = r["timing"]
        models = " | ".join(f(tm["model_ms"][m]) for m in ("Cardiac", "Seizure", "Stroke"))
        print(f"   {r['scenario']:36s} {r['start']:>6s} {f(tm['tick_ms']):>20s} {f(tm['late_ms']) if realtime else 'n/a (full speed)':>20s}   {models}")


def quality_findings(results):
    """Main's quality gate. The ventricular fibrillation scenario (a `reference`) is not checked for an alarm before
    the labelled event: its alarm is meant to come before the earliest possible onset, and its result is given
    relative to the ICU monitor's alarm (see pipeline/scenarios.py). The alarms of the monitoring history are
    unverified and are not in `other_alarms`."""
    findings = []
    for result in results:
        if result.get('same_as'):
            continue
        if result['expected'] != 'Normal' and result['detected_at'] is None:
            findings.append(f"{result['scenario']} [{result['start']}]: expected event missed")
        if result['other_alarms']:
            findings.append(f"{result['scenario']} [{result['start']}]: unexpected final alarms")
        if result['delay'] is not None and result['delay'] < 0 and not result.get('reference'):
            findings.append(f"{result['scenario']} [{result['start']}]: final alarm preceded the labelled event")
    return findings


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--realtime", action="store_true", help="play at the real rate (measures loop lateness)")
    ap.add_argument("--only", nargs="*", help="scenario names to play (default: all)")
    ap.add_argument("--start", choices=["event", "before", "both"], default="both",
                    help="start choice: event = 0:00 at the event start, before = 25 s before it (default: both)")
    ap.add_argument("--fresh", action="store_true",
                    help="compute every monitoring history again instead of using the saved one (nothing is saved)")
    ap.add_argument('--smoke', action='store_true', help='Check execution only; still report quality failures')
    ap.add_argument('--json-report', help='Write machine-readable scenario results')
    return ap.parse_args()


async def main(args):
    from pipeline.scenarios import STARTS, build_scenarios
    from server.car_loop import CarLoop
    from server.model_workers import start_workers
    from server.xai_workers import start_xai

    accelerometer_check()
    print("\nLoading data and models ...")
    scenarios = build_scenarios(log=lambda m: print("  ", m))
    if args.only:
        unknown = [n for n in args.only if n not in {s.name for s in scenarios}]
        if unknown:
            sys.exit(f"Unknown scenario name(s): {', '.join(unknown)}\nUse the exact names (with quotes):\n"
                     + "\n".join(f'  "{n}"' for n in dict.fromkeys(s.name for s in scenarios)))
        scenarios = [s for s in scenarios if s.name in args.only]
    starts = list(STARTS) if args.start == "both" else [args.start]
    scenarios = sorted([s for s in scenarios if s.start in starts], key=lambda s: starts.index(s.start))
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

    loop = CarLoop(scenarios, workers, send, infos, xai=xai, xai_info=xai_info, store=not args.fresh)
    results, done = [], {}
    print(f"\n2. SCENARIOS (played {'in REAL TIME' if args.realtime else 'at full speed'}, same code as the dashboard)")
    for sc in scenarios:
        same = (sc.name, sc.history, sc.duration)
        if same in done:                  # identical in both start choices (normal driving, ventricular fibrillation)
            r = dict(done[same], start=sc.start, start_text=STARTS[sc.start]["label"], same_as=done[same]["start"])
            results.append(r)
            print(f"   {sc.name:36s} [{sc.start:6s}] identical to the '{STARTS[r['same_as']]['label']}' version: not played again")
            continue
        t0 = time.perf_counter()
        r = done[same] = await loop.run(sc, realtime=args.realtime)
        results.append(r)
        hist_src = next((m.get("source") for m in reversed(loop.drive.messages) if m.get("type") == "history"), None)
        print(f"   {sc.name:36s} [{sc.start:6s}] {sc.history:4.0f} s history"
              f"{f' ({hist_src})' if hist_src else ''} + {sc.duration:4.0f} s on screen, played in "
              f"{time.perf_counter() - t0:5.1f} s{'   SIMULATED' if sc.simulated else ''}")
    for w in workers.values():
        w.close()
    if xai is not None:
        xai.close()

    print("\nRESULTS (signal seconds; 0 = Play = start of the visible replay, negative = monitoring history)")
    head = (f"{'scenario':36s} {'start':6s} {'history':>7s} {'event':>6s} {'1st over':>8s} {'alarm':>6s} "
            f"{'Play->alarm':>11s} {'event->alarm':>12s} {'confirm':>7s} {'target':>7s}  {'result':42s} "
            f"{'unverified (history)':>20s}  other alarms")
    print(head + "\n" + "-" * (len(head) + 10))
    f1 = lambda v: "-" if v is None else f"{v:.1f}"          # noqa: E731
    for r in results:
        delay = "-" if r["delay"] is None else f"{r['delay']:+.1f} s"
        play = "-" if r["play_to_alarm"] is None else f"{r['play_to_alarm']:.1f} s"
        if r["play_to_alarm"] is not None and r["play_to_alarm"] < 0:
            play = "on at 0:00"                     # already in alarm when Play is pressed
        if r["reference"]:
            delay = "(see result)"
        tgt = f"{r['target']['seconds']} s" if r["target"] else "-"
        un = len(r["unverified_alarms"])
        un = f"{un} ({', '.join(f'{a:.0f}' for a, _ in r['unverified_alarms'])} s)" if un else "0"
        fa = [f"{s} at {a:.0f} s" for a, s in r["other_alarms"]]
        name = r["scenario"] + (" (SIM)" if r["simulated"] else "")
        print(f"{name:36s} {r['start']:6s} {r['history']:6.0f}s {f1(r['event_start']):>6s} {f1(r['first_over']):>8s} "
              f"{f1(r['detected_at']):>6s} {play:>11s} {delay:>12s} {f1(r['confirm']):>7s} {tgt:>7s}  "
              f"{r['verdict']:42s} {un:>20s}  {', '.join(fa) or 'none'}")
    print("\nstart: event = 0:00 (Play) at the annotated event start; before = 0:00 25 s before it. Ventricular fibrillation")
    print("starts 30 s before the ICU monitor's alarm in both (its model alarms before the earliest possible onset): its")
    print("result is given relative to the ICU alarm, not as a detection time. Normal driving has no event: same in both.")
    print("event = annotated event start (cardiac: 290 s of the CinC record, the EARLIEST possible onset: the ICU")
    print("alarm is 10 s later); 1st over = first window of the expected model over its threshold after the event start;")
    print("alarm = confirmed alarm; Play->alarm = alarm - 0:00; event->alarm = alarm - event start (compared with the")
    print("target, slide 23); confirm = alarm - 1st over (the rule's own wait).")
    print("unverified (history) = alarms raised during the monitoring history (times before 0:00): the minutes before an")
    print("ICU alarm are not annotated and ICU patients often have arrhythmias before it, so they are neither confirmed")
    print("nor counted as false alarms. Normal driving is the false-alarm test.")
    print("ALARM BEFORE EVENT = the expected alarm was already on at the event start: not a detection (it started before")
    print("the annotated onset).")
    print("\nPER MODEL: highest probability before / after the event start (threshold), alarm windows / runs")
    thr = {i["model"]: i["threshold"] for i in infos}
    for r in results:
        if r.get("same_as"):
            continue
        cells = []
        for m, v in r["models"].items():
            b = "-" if v["max_before"] is None else f"{v['max_before']:.2f}"
            a = "-" if v["max_after"] is None else f"{v['max_after']:.2f}"
            cells.append(f"{m} {b}/{a} (thr {thr[m]:.2f}) {v['alarms']}/{v['runs']}")
        print(f"   {r['scenario']:36s} {r['start']:6s} " + " | ".join(cells))
    print_xai(results, xai is not None)
    print_timing(results, args.realtime)
    if errors:
        print(f"\n{len(errors)} ERROR(S) during the runs (see above).")
    findings = quality_findings(results)
    if args.json_report:
        from pathlib import Path
        Path(args.json_report).write_text(json.dumps({'results': results, 'errors': errors, 'quality_findings': findings},
                                                     indent=2, default=str), encoding='utf-8')
    if findings:
        print('\nQUALITY GATE: FAILED (synthetic replay is not model validation)')
        for finding in findings:
            print('  ', finding)
    else:
        print('\nQUALITY GATE: passed')
    if errors or (findings and not args.smoke):
        sys.exit(1)


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    cli = parse_args()
    from server.preflight import version_message, version_problems
    if version_problems():
        sys.exit("The models need the pinned library versions.\n" + version_message(version_problems()))
    asyncio.run(main(cli))
