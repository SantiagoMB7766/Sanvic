import argparse
import json
import time
import tracemalloc
from collections import deque
from dataclasses import asdict
from pathlib import Path
import cv2
from .engine import Engine, Settings
from .sources import open_source
from .episodes import EpisodeSegmenter, EpisodeSettings

def run(args):
    if type(args.max_episodes) is not int or not 1 <= args.max_episodes <= 4096:
        raise ValueError('--max-episodes must be an integer between 1 and 4096')
    engine = Engine(Settings(idle_fps=args.idle_fps, active_fps=args.active_fps,
                             buffer_bytes=args.buffer_mib * 1024 * 1024))
    segmenter = EpisodeSegmenter(EpisodeSettings(
        motion_threshold=engine.cfg.motion_threshold, quiet_seconds=engine.cfg.hold_seconds))
    episodes = deque(maxlen=args.max_episodes)
    completed_episodes = 0
    tracemalloc.start()
    start = time.perf_counter()
    cpu = time.process_time()
    try:
        with open_source(args.source, args.seconds) as source:
            source_kind = source.kind
            for t, frame in source.frames:
                status = engine.process(frame,t)
                episode = segmenter.update(t, status['motion'])
                if episode is not None:
                    episodes.append(episode)
                    completed_episodes += 1
                if args.preview:
                    view = frame.copy()
                    cv2.putText(view, f"SANVIC | {'ACTIVE' if status['active'] else 'IDLE'} | {status['buffer_bytes']/1024:.0f} KiB",(8,28),cv2.FONT_HERSHEY_SIMPLEX,.65,(0,255,0),2)
                    cv2.imshow('Sanvic local experiment',view)
                    if cv2.waitKey(1)&255 == ord('q'):
                        break
    finally:
        if args.preview:
            cv2.destroyAllWindows()
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    episode = segmenter.finish()
    if episode is not None:
        episodes.append(episode)
        completed_episodes += 1
    elapsed = time.perf_counter()-start
    result = engine.stats() | {'source_kind': source_kind,
        'idle_fps': args.idle_fps, 'active_fps': args.active_fps, 'buffer_limit_bytes': engine.cfg.buffer_bytes,
        'wall_seconds': round(elapsed,4), 'cpu_seconds': round(time.process_time()-cpu,4),
        'python_peak_traced_bytes': peak, 'throughput_input_fps': round(engine.frames/max(elapsed,1e-9),2),
        'visual_activity': {'schema_version': 1, 'observation': 'visual_change',
            'classification': None, 'settings': asdict(segmenter.settings),
            'completed_episodes': completed_episodes,
            'retained_episodes': len(episodes),
            'evicted_episodes': completed_episodes - len(episodes),
            'episodes': [asdict(item) for item in episodes]}}
    if engine.frames == 0:
        raise RuntimeError('No frames received')
    text = json.dumps(result, indent=2, allow_nan=False)
    print(text)
    if args.report:
        Path(args.report).write_text(text+'\n', encoding='utf-8')

def main():
    p = argparse.ArgumentParser(description='Sanvic | local experimental video engine')
    p.add_argument('--source',default='synthetic',help='synthetic, webcam or path to a local video')
    p.add_argument('--seconds',type=float,default=24)
    p.add_argument('--idle-fps',type=float,default=2)
    p.add_argument('--active-fps',type=float,default=10)
    p.add_argument('--buffer-mib',type=int,default=8)
    p.add_argument('--max-episodes',type=int,default=128,
                   help='Maximum completed visual-change episodes retained in the report (1-4096)')
    p.add_argument('--preview',action='store_true')
    p.add_argument('--report',help='Optional local JSON metrics file; never contains images')
    try:
        run(p.parse_args())
    except (ValueError,RuntimeError,OSError,cv2.error) as exc:
        p.exit(1,f'Sanvic: {exc}\n')

if __name__ == '__main__':
    main()
