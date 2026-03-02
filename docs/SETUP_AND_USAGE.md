# Setup and Usage

Install:
python3 -m pip install --user --break-system-packages -r requirements.txt

Run seed:
python3 bulk_seed.py --max-pages 20 --out data/seed_output.csv

Run delta:
python3 delta_update.py --db data/p24.sqlite --max-pages 5 --export data/delta_latest.csv
