import GTC
import ZENER_functions as Z_fns

"""
Fix_predictions.py

A TEMPORARY script to correct wrong values of k and Exp U in the Predictions table.
Only prediction ids 1 to 52 (inclusive) are affected.

    Tim Lawson,
    25/02/2026.
"""

# ___________MAIN SCRIPT________________

# Connect to Resistors database:
db_connection = Z_fns.db_connect()
curs = db_connection.cursor()

# Get list of prediction records affected:
query = f"SELECT Pred_Id, V_su, V_df FROM Predictions WHERE Pred_Id <= 52;"
curs.execute(query)
rows = curs.fetchall()

for row in rows:
    pred_id = row[0]
    stdu = row[1]
    dof = row[2]
    cov_fact = GTC.rp.k_factor(dof)
    exp_u = stdu*cov_fact
    query = f"UPDATE Predictions SET V_k={cov_fact}, V_Expu={exp_u} WHERE pred_id={pred_id};"
    curs.execute(query)

db_connection.commit()
curs.close()
if db_connection:
    db_connection.close()