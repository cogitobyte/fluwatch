"""One command to run the whole pipeline.

  python run.py            -> leakage tests, then train + evaluate + save model, then predict
  python run.py --quick    -> same, but skip the slow rolling validation
  python run.py predict    -> only make new predictions with the saved model (weekly use)
  python run.py test       -> only the leakage tests
  python run.py app        -> open the dashboard (reads the CSVs above; no training)
  python run.py phase1     -> Phase 1: location-free model, experiments A-D, report + models/flu/ (10-20 min)
  python run.py phase1 --quick   -> same, but skips experiments C and D
  python run.py phase1 --report  -> only rebuild reports/phase1_results.md from the saved results (seconds)
  python run.py phase1 --d2      -> test D2: provisional lines for hospitals with 1-2 seasons (about 10 min)
  python run.py demo-data        -> rebuild the two demo hospitals + their backtest model
  python run.py refresh-national -> rebuild the country-level data after adding newer CDC files to data/raw/
  python run.py screenshots      -> screenshots of the hospital app (8 cases x 1440/390px) -> docs/screens/
  python run.py hospital --file <csv|xlsx> [--name "..."]   -> check + forecast + backtest a hospital upload
  python run.py hospital --demo general|urgent              -> the same for a demo hospital
"""
import asyncio
import os
import sys
from pathlib import Path


def run_app():
    """Launch the FluWatch dashboard (Streamlit) in this Python process."""
    root = Path(__file__).resolve().parent
    os.chdir(root)   # so .streamlit/config.toml (the FluWatch theme) is always picked up
    if sys.platform == "win32":
        # Python 3.10's default Windows event loop can stop accepting connections after a browser
        # drops one abruptly ("WinError 64 ... Accept failed on a socket"). The selector loop doesn't.
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    from streamlit.web import cli as stcli
    sys.argv = ["streamlit", "run", str(root / "app" / "dashboard.py")]
    sys.exit(stcli.main())


def run_tests():
    from tests import test_data_in, test_hospital, test_leakage, test_prepare, test_storage
    print("=== Leakage tests ===")
    for name, test in test_leakage.ALL_TESTS:
        test()
        print(f"Test {name}: PASS")
    print("=== Hospital engine tests ===")
    test_hospital.run_all()
    print("=== Prepare tests ===")
    test_prepare.run_all()
    print("=== Storage tests (local and cloud mode) ===")
    test_storage.run_all()
    print("=== Data-in flow tests (upload, check & learn) ===")
    test_data_in.run_all()


if __name__ == "__main__":
    args = sys.argv[1:]
    if "app" in args:          # dashboard only: no need to import the training code
        run_app()
        sys.exit()

    from src import predict, train
    if "screenshots" in args:
        sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
        import screenshots
        sys.exit(screenshots.main())
    elif "refresh-national" in args:
        from src import national
        national.refresh()
    elif "hospital" in args:
        from src import hospital
        hospital.cli(args)
    elif "demo-data" in args:
        from src import demo
        demo.main()
    elif "phase1" in args and "--report" in args:
        from src import phase1
        phase1.report_only()
    elif "phase1" in args and "--d2" in args:
        from src import phase1
        phase1.run_d2()
    elif "phase1" in args:      # location-free model: leakage tests first, then the experiments
        from src import phase1
        run_tests()
        print("\n=== Phase 1: location-free model ===")
        phase1.main(quick="--quick" in args)
    elif "test" in args:
        run_tests()
    elif "predict" in args:
        predict.main()
    else:
        run_tests()
        print("\n=== Training ===")
        train.main(skip_rolling="--quick" in args)
        print("\n=== Predicting the latest week ===")
        predict.main()
