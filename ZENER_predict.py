import GTC
import math
import datetime as dt
import ZENER_functions as Z_fns

DT_FMT = '%Y-%m-%d %H:%M:%S'
DT_EXAMPLE = 'yyyy-mm-dd HH:MM:SS'
DATE_U = 0.1  # in days
DATE_DF = 8

"""
ZENER_predict.py

A script to predict the value of a Zener reference on a user-specified date, derived from historic data stored in the
ZENERS.db database. This script relies on functions in ZENER_functions.py.

    Tim Lawson,
    13/11/2025.
"""

# ___________MAIN SCRIPT________________

# Connect to Resistors database:
db_connection = Z_fns.db_connect()
curs = db_connection.cursor()

# Collect Zener specs
ser_num = input('\nSerial number (usually last 4 digits): ')
make_model = Z_fns.SN_2_MAKE_MODEL[ser_num]
tap_name = input('\nTap name: ')

'''
Define data date-window from which prediction is derived.
'''
# Set earliest data date, to use for prediction:
t0_str = input(f'\nSTART date for prediction data ({DT_EXAMPLE}) '
               f'or <Enter> for default (earliest in database): ')
if t0_str == '':  # default to earliest measurement date
    query = 'select Date_Time from Results ORDER BY Date_Time ASC LIMIT 1;'
    curs.execute(query)
    t0_str = curs.fetchone()[0]  # String representation, for use in query, later
    print(f'Window start-date:\t{t0_str}')
    t0 = dt.datetime.strptime(t0_str, DT_FMT)  # Earliest date in database
else:
    t0 = dt.datetime.strptime(t0_str, DT_FMT)

# Set latest data date, to use for prediction:
t1_str = input(f'\nEND date for prediction data ({DT_EXAMPLE}) or <Enter> for now: ')
if t1_str == '':  # default to now
    t1 = dt.datetime.now()
    t1_str = dt.datetime.strftime(t1, DT_FMT)  # String representation, for use in query, later
    print(f'Window end-date:\t{t1_str}')
else:
    t_1 = dt.datetime.strptime(t1_str, DT_FMT)

'''
Pull data from database.
'''
# Select files that:
#   * Relate to the correct serial number & tap,
#   * Are not contaminated by bad data (failed DC check) and
#   * Are within the date window.
headings = 'Filename, Date_Time, Vduc, Vcsu, Vdof'
query = f"SELECT {headings} FROM Results WHERE Ser_Num='{ser_num}' and Tap_Name='{tap_name}' " \
        f"AND Filename NOT IN (SELECT DISTINCT Filename FROM RawMeas WHERE DC_chk_OK=0) " \
        f"AND Date_Time BETWEEN '{t0_str}' and '{t1_str}' ORDER BY Date_Time ASC;"
curs.execute(query)
rows = curs.fetchall()  # List of lists (rows) of table entries.
filelist = [row[0] for row in rows]  # All relevant filenames

times = []
vducs = []
print(f'\nThese are the {len(rows)} relevant data files:')
for row in rows:
    print(row[0])
    time_dt = dt.datetime.strptime(row[1], DT_FMT)  # date-time object
    time_days = time_dt.timestamp()/86400  # Days from epoch (float)
    times.append(time_days)
    vducs.append(GTC.ureal(row[2], row[3], row[4]))  # Vduc as a GTC.ureal

# We'll need to know the times (as str) of the 1st and last data points in the prediction data:
t_first_days = times[0]
t_first_dt = dt.datetime.fromtimestamp(t_first_days*86400)
t_first_str = dt.datetime.strftime(t_first_dt, DT_FMT)

# Most recent data timestamp will be the reference date for the prediction:
t_last_days = times[-1]  # Days from epoch (float)
t_last_dt = dt.datetime.fromtimestamp(t_last_days*86400)
t_last_str = dt.datetime.strftime(t_last_dt, DT_FMT)

# Set prediction date:
p_date_str = input(f'\nPrediction date ({DT_EXAMPLE}) or "n" for now: ')
if p_date_str == 'n':
    print('Default prediction date selected')
    p_date = dt.datetime.now()  # datetime object
    # print(p_date)
    p_date_str = dt.datetime.strftime(p_date, DT_FMT)  # String representation
    print(f'Selected prediction date:\t{p_date_str}')
else:
    p_date = dt.datetime.strptime(p_date_str, DT_FMT)  # datetime object
p_date_days = GTC.ureal(p_date.timestamp()/86400, DATE_U, DATE_DF)

# Convert absolute times to relative times (ref to data end date):
rel_times = [t-t_last_days for t in times]  # Relative to most recent data timestamp (in days).
ureal_rel_times = [GTC.ureal(rt, DATE_U, DATE_DF) for rt in rel_times]  # List of uncertain numbers
t_vals = [rt.x for rt in ureal_rel_times]
t_uncs = [rt.u for rt in ureal_rel_times]
v_vals = [v.x for v in vducs]
v_uncs = [v.u for v in vducs]

# Fit to data (Volts vs. days) - type A:
# V0 is the predicted voltage at the MOST RECENT timestamp, (NOT at time 'zero').
dof = len(v_vals)-2  # Doesn't propagate std unc & dofs of individual measurements
V0_a, drift = GTC.ta.line_fit_wtls(t_vals, v_vals, t_uncs, v_uncs, dof=dof).a_b
nV_d_drift = drift*1e9  # V/day -> nV/day
# row[1] is the date-time of the most recent result in the Zeners database Results table
print(f'\nFit parameters (type A):\nV0 ({row[1]}) = {V0_a.x} +/- {V0_a.u} V, dof={V0_a.df};'
      f'\ndrift = {nV_d_drift.x} +/- {nV_d_drift.u} nV/day, dof={nV_d_drift.df}')

# Fit to data (Volts vs. days) - type B:
V0_b, drift_b = GTC.tb.line_fit_wtls(ureal_rel_times, vducs).a_b
nV_d_drift_b = drift_b*1e9  # V/day -> nV/day
print(f'\nFit parameters (type B):\nV0 ({row[1]}) = {V0_b.x} +/- {V0_b.u} V, dof={V0_b.df};'
      f'\ndrift = {nV_d_drift_b.x} +/- {nV_d_drift_b.u} nV/day, dof={nV_d_drift_b.df}')

# Merge type A & B:
V0 = GTC.ta.merge(V0_a, V0_b)
V0_k = GTC.rp.k_factor(V0.df)
V0_ExpU = V0.u * V0_k
print(f'k = {V0_k}; EU = {V0_ExpU}')

# Finally, report predicted value:
V_predict = drift * (p_date_days - t_last_days) + V0
V_predict_k = GTC.rp.k_factor(V_predict.df)
V_predict_ExpU = V_predict.u * V_predict_k
print(f'\nValue of [s/n {ser_num}, tap {tap_name}] on {p_date_str} is:\n'
      f'{V_predict.x:.10f} +/- {V_predict.u:.2g}, dof = {V_predict.df:,.1f}')

'''
Write to the relevant database tables:
* Predictions (Pred_Id is auto-generated)
* Res__Predictions (Associate this Pred_Id to all files in filelist)
* RawMeas_Predictions (Associate this Pred_Id to all relevant raw measurements)
'''
response = input('\nConfirm commit to database (y,n)?: ')
if response == 'y':
    comment = input('Optional comment for this prediction (e.g.: Value for calibration ...): ')

    print('\nWriting prediction to database ...')

    # Write to Predictions table:
    headings = "Date, Make_Model, Ser_Num, Tap_Name, V, V_su, V_df, V_k, V_ExpU, Comment,"\
               " Data_start, Data_end, Drift, Drift_unc, Drift_dof, Ref_t,"\
               " V0, V0_unc, V0_dof"
    values = f"'{p_date_str}', '{make_model}', '{ser_num}', '{tap_name}',"\
             f" {V_predict.x}, {V_predict.u}, {V_predict.df}, {V_predict_k}, {V_predict_ExpU}, '{comment}',"\
             f" '{t0_str}', '{t1_str}', {drift.x}, {drift.u}, {drift.df}, '{t_last_str}',"\
             f" {V0.x}, {V0.u}, {V0.df}"
    query = f"INSERT OR REPLACE INTO Predictions ({headings}) VALUES ({values});"
    print(query)
    curs.execute(query)
    db_connection.commit()  # Need database up-to-date at this point

    # Retrieve latest auto-generated Pred_Id:
    query = 'SELECT Pred_Id FROM Predictions ORDER BY Pred_Id DESC LIMIT 1'
    curs.execute(query)
    pred_id = curs.fetchone()[0]
    print(f'This prediction has id {pred_id}')

    for file in filelist:
        # Write to Res_Predictions table ('What results/csv files contributed to this prediction?'
        # OR 'Which predictions rely on this result/csv file?'):
        headings = 'Filename, Pred_Id'
        values = f"'{file}' ,{pred_id}"
        query = f"INSERT OR REPLACE INTO Res_Predictions ({headings}) VALUES ({values});"
        curs.execute(query)

        # select all raw measurement timestamps for this file:
        query = f"SELECT t_mins FROM RawMeas WHERE filename = '{file}';"
        curs.execute(query)
        rows = curs.fetchall()  # list of timestamps
        for r in rows:
            # Write to RawMeas_Predictions table ('What raw measurements contributed to this prediction?'
            # OR 'Which predictions rely on this raw measurement?):'
            # print(f'\tWriting to RawMeas_predictions table: {file}, {r[0]}, {pred_id}')
            headings = 'Filename, Raw_t_mins, Pred_Id'
            values = f"'{file}', {r[0]}, {pred_id}"
            query = f"INSERT OR REPLACE INTO RawMeas_Predictions ({headings}) VALUES ({values});"
            curs.execute(query)

    db_connection.commit()  # Assign all updates to database.

# Tidy up.
print('Closing database.')
curs.close()
if db_connection:
    db_connection.close()
