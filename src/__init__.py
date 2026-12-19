import os
import warnings

# joblib prints a harmless warning on Windows when it cannot count physical cores
os.environ.setdefault("LOKY_MAX_CPU_COUNT", str(os.cpu_count()))
warnings.filterwarnings("ignore", message="Could not find the number of physical cores")
