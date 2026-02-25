import ZENER_functions as Z_fns

"""
Fix_tap_name_delim.py

A TEMPORARY script to correct wrong ',' delimiters in tap names in the Results table.
Affects 1.018V and 0.1V records.

    Tim Lawson,
    25/02/2026.
"""

# ___________MAIN SCRIPT________________

# Connect to Resistors database:
db_connection = Z_fns.db_connect()
curs = db_connection.cursor()

# Get list of Results records affected:
query = f"SELECT Filename, Tap_Name FROM Results WHERE Tap_Name LIKE '%,%';"
curs.execute(query)
rows = curs.fetchall()

for row in rows:
    filename = row[0]
    tap_name_old = row[1]
    tap_name_new = tap_name_old.replace(',', '.')
    query = f"UPDATE Results SET Tap_Name='{tap_name_new}' WHERE Filename='{filename}';"
    curs.execute(query)

db_connection.commit()
curs.close()
if db_connection:
    db_connection.close()