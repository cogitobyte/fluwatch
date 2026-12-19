"""One command to run the whole pipeline.

  python run.py            -> leakage tests, then train + evaluate + save model, then predict
  python run.py --quick    -> same, but skip the slow rolling validation
  python run.py predict    -> only make new predictions with the saved model (weekly use)
  python run.py test       -> only the leakage tests
  python run.py app        -> open the dashboard (reads the CSVs above; no training)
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
    from tests import test_leakage
    print("=== Leakage tests ===")
    test_leakage.test_features_do_not_use_the_future(); print("Test A (features use only the past): PASS")
    test_leakage.test_thresholds_use_past_seasons_only(); print("Test B (thresholds use only past seasons): PASS")


if __name__ == "__main__":
    args = sys.argv[1:]
    if "app" in args:          # dashboard only: no need to import the training code
        run_app()
        sys.exit()

    from src import predict, train
    if "test" in args:
        run_tests()
    elif "predict" in args:
        predict.main()
    else:
        run_tests()
        print("\n=== Training ===")
        train.main(skip_rolling="--quick" in args)
        print("\n=== Predicting the latest week ===")
        predict.main()
