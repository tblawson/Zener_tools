import ZENER_functions as Z_fns

"""
A TEMPORARY script to correct the DataProof 320B tap names. At the time the data was acquired, the tap names
were assigned the form 'ch<n>-zero' but for conformity this should be simplified to 'ch<nn>'(zero-padded
for single digit channels).
    Tim Lawson,
    19/11/2025.
"""

# ___________MAIN SCRIPT________________

# Connect to Resistors database:
db_connection = Z_fns.db_connect()
curs = db_connection.cursor()

# Get list of files affected:
query = f"SELECT Filename, Tap_Name FROM Results WHERE Make_Model = 'Dataproof 320B' AND Serial_Num='1544';"
curs.execute(query)
rows = curs.fetchall()

# Now update Tap_Names:
for row in rows:  # 160 rows
    file = row[0]
    old_tap_name = row[1]
    ch_num = int(old_tap_name.lstrip('ch').rstrip('-zero'))
    new_tap_name = f'ch{ch_num:02d}'
    # print(f'{old_tap_name}\t-->\t{new_tap_name}')
    query = f"UPDATE Results SET Tap_Name='{new_tap_name}' WHERE Filename='{file}';"
    curs.execute(query)

db_connection.commit()
curs.close()
if db_connection:
    db_connection.close()
