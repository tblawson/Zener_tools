import GTC
import math
import ZENER_functions as Z_fns


"""
A script to analyse PJVS ZENERcal data. This script relies on functions in ZENER_functions.py that provide
a list of .csv files relating to one particular tap of one particular zener, identified by its short-form
serial number (last 4 digits).
    Tim Lawson,
    29/08/2025.
"""

# These values aren't needed if not applying a gain correction.
# GAIN_DVM_POS = GTC.ureal(0.99980004, 1.6e-7 / 2.0, GTC.rp.k_to_dof(2.0), 'dvm_gain_pos')  # S22140(2023) s/n 518
# GAIN_DVM_NEG = GTC.ureal(1.00020004, 1.6e-7 / 2.0, GTC.rp.k_to_dof(2.0), 'dvm_gain_neg')  # S22140(2023) s/n 518


# def apply_gain(v):
#     """
#     THIS FUNCTION ISN'T REALLY NEEDED SINCE THE EFFECT ON THE FINAL RESULT IS NEGLIGIBLE (~1E-6 nV)
#     Correct dvm gain and calculate reference voltage
#     :param v: DVM voltage, V (float)
#     :return: Corrected voltage, V (ureal)
#     """
#     if v >= 0:   # positive polarity
#         return GTC.result(v/GAIN_DVM_POS, 'v_pos_duc')
#     else:  # negative polarity
#         return GTC.result(v/GAIN_DVM_NEG, 'v_neg_duc')
#
#
# def get_fit(t, v, func='ols_a'):
#     """
#     THIS FUNCTION ISN'T NEEDED IF ONLY USING ORDINARY LEAST SQUARES
#     Apply an x_y fit of the data t versus v, using the fitting function func.
#     :param t: (list of floats) x data.
#     :param v: (list of ureal) y data.
#     :param func: (string) Descriptor for the fitting function. 'xxx_a' uses a type-A line fit; 'xxx_b' uses a type-B.
#     :return: A GTC line-fit object.
#     """
#     v_uncs = [i.u for i in v]
#     v_vals = [i.x for i in v]
#
#     FIT_FNS = {'ols_a': GTC.ta.line_fit(t, v_vals), 'ols_b': GTC.tb.line_fit(t, v),
#                'wls_a': GTC.ta.line_fit_wls(t, v_vals, v_uncs), 'wls_b': GTC.tb.line_fit_wls(t, v)}
#
#     return FIT_FNS[func]  # Access fit params with .a_b parameter of returned fit object


# ___________MAIN SCRIPT________________
dataset, filenames, zip_dir = Z_fns.read_raw_data()

# Connect to Resistors database:
db_connection = Z_fns.db_connect()
curs = db_connection.cursor()

db_write = False  # Default behaviour is to NOT write to the database.
if input('Write to ZENER.db database (y,n)? ') == 'y':
    db_write = True

# Type B's:
# Extract most recent value of each contribution from db.
typeBs = {}
type_B_labels = {'V_f': 'freq-stab',
                 'V_L': 'bias-I-leak',
                 'V_0': 'scanner-zero',
                 'V_C': 'cert-offset',
                 'V_l': 'lead-res'}
for typeB, label in type_B_labels.items():
    query = f"SELECT * FROM TypeB_Uncerts WHERE label='{label}' ORDER BY Valid_Date DESC LIMIT 1;"
    curs.execute(query)
    row = curs.fetchone()  # single-row fetch (rather than fetchall()'s multi-row fetch)
    typeBs[typeB] = {'id': row[0], 'val': row[3], 'unc': row[4], 'dof': row[5], 'label': type_B_labels[typeB],
                     'u_real': GTC.ureal(row[3], row[4], row[5], type_B_labels[typeB])}

# V_f = GTC.ureal(0, 1e-9, 8, 'freq-stab')  # Microwave frequency stability. 1e-12*Vduc_ta.x
# V_L = GTC.ureal(0, 10e-9, 8, 'bias-I-leak')  # Bias-I leakage (shifts position on V-step). 5e-16
# V_0 = GTC.ureal(0, 30e-9, 8, 'scanner-zero')  # Scanner zero (worst case)
# V_C = GTC.ureal(-1.09e-9, 4.5e-9, 8, 'cert-offset')  # NIST certification offset correction.
# V_l = GTC.ureal(0, 1e-16, 8, 'lead-res')  # Lead resistance + DVM input-Z.

for file in filenames:  # Each file
    filename = file
    file_data = Z_fns.parse_filename(file)
    print(f'\n\n\n____ {filename} ____\n')
    for key, value in file_data.items():
        print(f'\t{key}: {value}')
    dataset_length = len(dataset[file]['data_pos1']['t'] +
                         dataset[file]['data_neg1']['t'] +
                         dataset[file]['data_pos2']['t'] +
                         dataset[file]['data_neg2']['t'])
    print(f'Dataset length: {dataset_length}')

    if db_write:
        # Write to "Raw_Meas" table.
        headings = 'Filename,Polarity,t_mins,Vpjvs,Vduc,Vduc_resid,DC_chk_slope, DC_chk_OK'
        V_nom = file_data['tap_v']
        for reversal_block in ('data_pos1', 'data_neg1', 'data_pos2', 'data_neg2'):  # dataset[file].keys()
            print(reversal_block)
            pol = dataset[file][reversal_block]['pol']
            V_pjvs = dataset[file][reversal_block]['Vpjvs']
            DC_chk_slope = dataset[file][reversal_block]['DC_chk_slope']
            DC_chk_OK = dataset[file][reversal_block]['DC_chk_OK']
            # print(f'{reversal_block}: Vpjvs={V_pjvs}, DC_chk_slope={DC_chk_slope} uV/mA, DC_chk_OK={DC_chk_OK}.')
            # Create list of (t, Vdvm) pairs:
            for t, Vdvm in zip(dataset[file][reversal_block]['t'], dataset[file][reversal_block]['Vdvm']):
                V_duc = V_pjvs - Vdvm
                V_duc_resid = V_duc - V_nom * pol  # Correct Vnom for polarity!
                values = f"'{file}',{pol},{t},{V_pjvs},{V_duc},{V_duc_resid},{DC_chk_slope},'{DC_chk_OK}'"
                query = f"INSERT OR REPLACE INTO Raw_Meas ({headings}) VALUES ({values});"
                print(f"Writing query:\t{query}")
                curs.execute(query)

    # Times: Don't care about the DC check info here, so consolidate time data by polarity.
    t_pos = dataset[file]['data_pos1']['t'] + dataset[file]['data_pos2']['t']
    t_neg = dataset[file]['data_neg1']['t'] + dataset[file]['data_neg2']['t']
    t_all = t_pos + t_neg
    '''
    The mean time t_av doesn't need to be a ureal, since its only purpose is to define a reference time for the
    voltage data. So, use GTC.fn.mean() instead of GTC.ta.estimate(). (The latter assumes we're trying to estimate the
    value of a normally-distributed measurand with dispersion due to type-A noise, which is NOT the case here).
    '''
    t_av = GTC.fn.mean(t_all)  # This is a simple float.
    print(f'\nFirst t = {t_all[0]} minutes')
    print(f'\nLast t = {t_all[-1]} minutes')
    print(f't_av = {t_av:.5} minutes\n')

    # Shift times relative to t_av:
    rel_t_pos = [t - t_av for t in t_pos]
    rel_t_neg = [t - t_av for t in t_neg]
    rel_t_all = [t - t_av for t in t_all]

    '''
    A note on fitting:
    Using an ordinary least squares fit mimics the results obtained from the NIST ZENERcal analysis. That
    approach ignores uncertainty information contained in each voltage measurement, arising from the DVM gain
    correction. In practice, the contribution of the gain correction uncertainty is only of the order 1e-15 V (1e-6 nV!)
    Since this is negligible, it's probably best to just use an ordinary least squares fit here (a la NIST).

    GTC's type-B fit algorithm probably double-counts some of the uncertainty, so this contribution is ignored.
    '''
    # Positive V's:
    V_pos1_pjvs = dataset[file]['data_pos1']['Vpjvs']
    V_pos2_pjvs = dataset[file]['data_pos2']['Vpjvs']
    print(f'V_pos1_pjvs = {V_pos1_pjvs}; V_pos2_pjvs = {V_pos2_pjvs}')

    V_pos1_duc = [V_pos1_pjvs - V for V in dataset[file]['data_pos1']['Vdvm']]  # DUC pos V-readings (float)
    V_pos2_duc = [V_pos2_pjvs - V for V in dataset[file]['data_pos2']['Vdvm']]  # DUC pos V-readings (float)
    V_pos_duc = V_pos1_duc + V_pos2_duc  # Consolidate Vpos data for fitting,
    intercept_pos_a, slope_pos_a = GTC.ta.line_fit(rel_t_pos, V_pos_duc).a_b  # (ureals)
    c_pos_a = GTC.result(intercept_pos_a, 'c_pos_a')  # Adding label, so it can be identified in the budget
    m_pos_a = GTC.result(slope_pos_a, 'm_pos_a')  # Adding label, so it can be identified in the budget

    # Negative V's
    V_neg1_pjvs = dataset[file]['data_neg1']['Vpjvs']
    V_neg2_pjvs = dataset[file]['data_neg2']['Vpjvs']
    print(f'V_neg1_pjvs = {V_neg1_pjvs}; V_neg2_pjvs = {V_neg2_pjvs}')

    V_neg1_duc = [V_neg1_pjvs - V for V in dataset[file]['data_neg1']['Vdvm']]  # DUC neg V-readings (float)
    V_neg2_duc = [V_neg2_pjvs - V for V in dataset[file]['data_neg2']['Vdvm']]  # DUC neg V-readings (float)
    V_neg_duc = V_neg1_duc + V_neg2_duc  # Consolidate Vneg data for fitting,
    intercept_neg_a, slope_neg_a = GTC.ta.line_fit(rel_t_neg, V_neg_duc).a_b  # (ureals)
    c_neg_a = GTC.result(intercept_neg_a, 'c_neg_a')  # Adding label, so it can be identified in the budget
    m_neg_a = GTC.result(slope_neg_a, 'm_neg_a')  # Adding label, so it can be identified in the budget

    # ------- RESULTS ------- :
    # Intercepts (+,-) both occur at t = t_av (rel_t_neg = rel_t_pos = 0):
    mean_v_a = (c_pos_a - c_neg_a) / 2
    mean_v = mean_v_a + typeBs['V_f']['u_real'] + typeBs['V_L']['u_real'] \
        + typeBs['V_0']['u_real'] + typeBs['V_C']['u_real'] + typeBs['V_l']['u_real']
    dataset[file]['Vduc'] = mean_v  # Adding Vduc (at t_av) to dataset
    mean_v_k = GTC.rp.k_factor(mean_v.df)
    mean_v_expu = mean_v_k * mean_v.u

    # Mean slope of pos and neg data:
    mean_drift_a = (m_pos_a + m_neg_a) / 2
    dataset[file]['drift'] = mean_drift_a  # Adding mean drift to dataset

    # Predicted values at start (i.e. t = 0, NOT at t_av):
    V_pos_0_a = slope_pos_a * (0 - t_av) + intercept_pos_a
    V_neg_0_a = slope_neg_a * (0 - t_av) + intercept_neg_a

    # Thermal offset at t = 0:
    th_offset_0_a = (V_pos_0_a + V_neg_0_a) / 2
    dataset[file]['offset_0'] = th_offset_0_a

    # Thermal offset at t_av:
    th_offset_av_a = (c_pos_a + c_neg_a) / 2
    dataset[file]['offset_tav'] = th_offset_av_a

    print(f'\n\tPos V(t=0) = {V_pos_0_a}')
    print(f'\tNeg V(t=0) = {V_neg_0_a}')
    print(f'\tMean V (at t_av) = {mean_v_a}')
    print(f'\tMean V (Type A & Type B, at t_av) = {mean_v}')
    print(f'\tMean drift = {mean_drift_a:3e} V/min')
    print(f'\tThermal_offset (t=0) = {th_offset_0_a:3e}')
    print(f'\tThermal_offset (t=t_av) = {th_offset_av_a:3e}\n')

    if db_write:
        # Write to "Conditions_Results" table.
        sn_2_make_model = {'5103': 'Fluke 732B',
                           '5203': 'Fluke 732B',
                           '5303': 'Fluke 732B',
                           '5403': 'Fluke 732B',
                           '5003': 'Fluke 732A',
                           '3010': 'Fluke 732C',
                           'U3212I18': 'Transmille 3310A',
                           'U3213I18': 'Transmille 3310A',
                           '1544': 'Dataproof 320B'
                           }
        headings = 'Filename,Archive,Date_Time,Make_Model,Serial_Num,Tap_Name,Tap_Value,Scanner_Ch,Power_Stat,' \
                   'Vduc,Unoise,Vcsu,Vdof,Vk,V_ExpU,' \
                   'Offset,Offset_u,Offset_df,' \
                   'Slope,Slope_u,Slope_df'
        d_t = file_data['date_time']
        make_mod = sn_2_make_model[file_data['serial_num']]
        s_n = file_data['serial_num']
        tap_n = file_data['tap_name']
        tap_v = file_data['tap_v']
        scan_ch = dataset[file]['scanner_ch']
        pow_stat = dataset[file]['pow_stat']
        values = f"'{file}','{zip_dir}','{d_t}','{make_mod}','{s_n}','{tap_n}',{tap_v},{scan_ch},{pow_stat}," \
                 f"{mean_v.x},{mean_v_a.u},{mean_v.u},{mean_v.df},{mean_v_k},{mean_v_expu}," \
                 f"{th_offset_av_a.x},{th_offset_av_a.u},{th_offset_av_a.df}," \
                 f"{mean_drift_a.x},{mean_drift_a.u},{mean_drift_a.df}"
        query = f"INSERT OR REPLACE INTO Conditions_Results ({headings}) VALUES ({values});"
        # print(f"Writing query:\t{query}")
        curs.execute(query)

        # Write to “Type_B__Conds_Results” joining table:
        headings = 'Filename,Type_B_Id'
        for B_key in typeBs.keys():
            B_id = typeBs[B_key]['id']
            values = f"'{file}',{B_id}"
            query = f"INSERT OR REPLACE INTO Type_B__Conds_Results ({headings}) VALUES ({values});"
            curs.execute(query)

    # Budget for mean V:
    u_components = [c_pos_a, c_neg_a]
    print(f'Budget for mean voltage:\nQUANTITY    \tSTD U.  \tDOF \tSENS.   \tCONTRIB (mean_V).')
    sum_comp_sq = 0  # Track variances
    for c in u_components:
        sens = GTC.rp.sensitivity(mean_v_a, c)
        comp = GTC.component(mean_v_a, c)
        sum_comp_sq += comp * comp
        line = f'{c.label:12s}\t{c.u:.2e}\t{c.df:4.1f}\t{sens:<9.2g}\t{comp:1.2e}'
        print(line)
    print(f'\tTotal std uncert (type A) = {math.sqrt(sum_comp_sq):.3g}')

    # Budget for mean drift:
    u_components = [m_pos_a, m_neg_a]
    print(f'\nBudget for mean drift:\nQUANTITY    \tSTD U.  \tDOF \tSENS.   \tCONTRIB (mean_drift).')
    sum_comp_sq = 0  # Track variances
    for c in u_components:
        sens = GTC.rp.sensitivity(mean_drift_a, c)
        comp = GTC.component(mean_drift_a, c)
        sum_comp_sq += comp * comp
        line = f'{c.label:12s}\t{c.u:.2e}\t{c.df:4.1f}\t{sens:<9.2g}\t{comp:1.2e}'
        print(line)
    print(f'\tTotal std uncert (type A) = {math.sqrt(sum_comp_sq):.3g}')

    # Budget for mean offset (t=t_av):
    u_components = [c_pos_a, c_neg_a]
    print(f'\nBudget for mean offset(t=t_av):\nQUANTITY    \tSTD U.  \tDOF \tSENS.   \tCONTRIB (mean_offset).')
    sum_comp_sq = 0  # Track variances
    for c in u_components:
        sens = GTC.rp.sensitivity(th_offset_av_a, c)
        comp = GTC.component(th_offset_av_a, c)
        sum_comp_sq += comp * comp
        line = f'{c.label:12s}\t{c.u:.2e}\t{c.df:4.1f}\t{sens:<9.2g}\t{comp:1.2e}'
        print(line)
    print(f'\tTotal std uncert = {math.sqrt(sum_comp_sq):.3g}')

# ------- COMBINED RESULT ------- :
Vduc_all = [dataset[k]['Vduc'] for k in filenames]  # List of Vduc's (1 per file)

'''
Using GTC.fn.mean() here because we want to propagate the uncertainties of the inputs through the averaging formula.
If we used GTC.ta.estimate(), that would throw away this info (and dof).
'''
Vduc_tab = GTC.result(GTC.fn.mean(Vduc_all), 'Vduc')  # (don't use GTC.ta.estimate() here!)
# Vduc_tab = GTC.result(GTC.ta.estimate(Vduc_all), 'Vduc')

# Vduc = Vduc_ta + V_f + V_L + V_0  # Type A and Type B. + V_C + V_l

print('\n------------------- SUMMARY ----------------------\n')
print(f'All results drawn from:\n{dataset["zip"]}')
print(f'\nMean voltage (combined) = {Vduc_tab}')

# Budget for combined results (t=t_av):
u_components = [typeBs['V_f']['u_real'], typeBs['V_L']['u_real'], typeBs['V_0']['u_real'],
                typeBs['V_C']['u_real'], typeBs['V_l']['u_real']]
print(f'\nBudget for combined results (t=t_av; n={len(filenames)}):'
      f'\nQUANTITY    \tSTD U.  \tDOF \tSENS.   \tCONTRIB (mean V, combined).')
sum_comp_sq = 0  # Track variances
for c in u_components:
    sens = GTC.rp.sensitivity(Vduc_tab, c)
    comp = GTC.component(Vduc_tab, c)
    sum_comp_sq += comp * comp
    line = f'{c.label:12s}\t{c.u:.2e}\t{c.df:4.1f}\t{sens:<9.2g}\t{comp:1.2e}'
    print(line)
print(f'\tTotal std uncert = {math.sqrt(sum_comp_sq):.3g}')
cov_fact = GTC.rp.k_factor(Vduc_tab.df)
Exp_U = cov_fact * Vduc_tab.u
print(f'\tTotal Exp uncert = {Exp_U:.3g}, k = {cov_fact:.2f}')

# Update database and tidy up:
if db_write:
    db_connection.commit()
    curs.close()
    db_connection.close()
