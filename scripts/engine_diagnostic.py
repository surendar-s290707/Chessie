"""Run the production adapter once: python scripts/engine_diagnostic.py --help."""
import argparse
import json
import logging
import os
from pathlib import Path
import platform
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import chess
import engine_analysis as engine


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--engine', help='Executable path; overrides STOCKFISH_PATH for this run')
    parser.add_argument('--save-local', action='store_true', help='Save verified path in ignored instance/stockfish-path.txt')
    parser.add_argument('--verbose', action='store_true', help='Include UCI traffic in stderr logs')
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO)
    if args.engine:
        os.environ['STOCKFISH_PATH'] = args.engine
    report = dict(platform=platform.platform(), architecture=platform.machine(), python=platform.python_version())
    started = time.monotonic()
    try:
        report['path'] = engine.engine_path()
        report['evaluation'] = engine.evaluate_position(chess.Board())
        report['health'] = engine.engine_health()
        if args.save_local:
            if os.environ.get('RENDER'):
                raise ValueError('On Render, configure STOCKFISH_PATH instead of a local path file.')
            target = engine.LOCAL_PATH_FILE
            path = str(Path(report['path']).resolve())
            if target.exists() and target.read_text().strip() != path:
                raise ValueError('Local configuration already exists; edit it explicitly instead of overwriting it.')
            target.parent.mkdir(exist_ok=True)
            target.write_text(path + '\n')
            report['saved_local_path'] = str(target)
        report['ok'] = True
        return_code = 0
    except engine.EngineFailure as error:
        report.update(ok=False, stage=error.stage, code=error.code, error=str(error))
        logging.exception('Engine diagnostic failed')
        return_code = 1
    except (OSError, ValueError) as error:
        report.update(ok=False, stage='local_configuration', error=str(error))
        return_code = 1
    finally:
        # Do not rely solely on atexit: python-chess owns a background event loop.
        engine.close_engine()
    # ru_maxrss is bytes on macOS and KiB on Linux; this command starts one child.
    if sys.platform.startswith('linux') or sys.platform == 'darwin':
        import resource
        divisor = 1048576 if sys.platform == 'darwin' else 1024
        report['engine_peak_rss_mib'] = round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / divisor, 2)
    report['elapsed_seconds'] = round(time.monotonic() - started, 3)
    print(json.dumps(report, indent=2))
    return return_code


if __name__ == '__main__':
    sys.exit(main())
