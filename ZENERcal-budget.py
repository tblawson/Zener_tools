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
all_typeBs = {}
type_B_labels = {'V_f': 'freq-stab',  # typeB: label
                 'V_L': 'bias-I-leak',
                 'V_0': 'scanner-zero',
                 'V_C': 'cert-offset',
                 'V_l': 'lead-res'}
for typeB, label in type_B_labels.items():
    query = f"SELECT * FROM TypeB WHERE label='{label}' ORDER BY Valid_Date DESC LIMIT 1;"  # Most recent version
    curs.execute(query)
    row = curs.fetchone()  # single-row fetch (rather than fetchall()'s multi-row fetch)
    all_typeBs[typeB] = {'id': row[0], 'val': row[3], 'unc': row[4], 'dof': row[5], 'label': type_B_labels[typeB],
                     'u_real': GTC.ureal(row[3], row[4], row[5], type_B_labels[typeB])}

for filename in filenames:  # Each file
    data_from_filename = Z_fns.parse_filename(filename)
    print(f'\n____ {filename} ____\n')
    for key, value in data_from_filename.items():
        print(f'\t{key}: {value}')
    dataset_length = len(dataset[filename]['data_pos1']['t'] +
                         dataset[filename]['data_neg1']['t'] +
                         dataset[filename]['data_pos2']['t'] +
                         dataset[filename]['data_neg2']['t'])
    print(f'Dataset length: {dataset_length}')

    if db_write:
        # Write to "RawMeas" table.
        headings = 'Filename,Polarity,t_mins,Vpjvs,Vduc,Vduc_resid,DC_chk_slope, DC_chk_OK'
        V_nom = dataset[filename]['tap_V']  # data_from_filename['tap_v']
        for reversal_block in ('data_pos1', 'data_neg1', 'data_pos2', 'data_neg2'):  # dataset[file].keys()
            print(reversal_block)
            pol = dataset[filename][reversal_block]['pol']
            V_pjvs = dataset[filename][reversal_block]['Vpjvs']
            DC_chk_slope = dataset[filename][reversal_block]['DC_chk_slope']
            DC_chk_OK = dataset[filename][reversal_block]['DC_chk_OK']

            # Create list of (t, Vdvm) pairs:
            for t, Vdvm in zip(dataset[filename][reversal_block]['t'], dataset[filename][reversal_block]['Vdvm']):
                V_duc = V_pjvs - Vdvm
                V_duc_resid = V_duc - V_nom * pol  # Correct Vnom for polarity!
                values = f"'{filename}',{pol},{t},{V_pjvs},{V_duc},{V_duc_resid},{DC_chk_slope},'{DC_chk_OK}'"
                query = f"INSERT OR REPLACE INTO RawMeas ({headings}) VALUES ({values});"
                print(f"Writing query:\t{query}")
                curs.execute(query)

    # Times: Don't care about the DC check info here, so consolidate time data by polarity.
    t_pos = dataset[filename]['data_pos1']['t'] + dataset[filename]['data_pos2']['t']
    t_neg = dataset[filename]['data_neg1']['t'] + dataset[filename]['data_neg2']['t']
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
    V_pos1_pjvs = dataset[filename]['data_pos1']['Vpjvs']
    V_pos2_pjvs = dataset[filename]['data_pos2']['Vpjvs']
    print(f'V_pos1_pjvs = {V_pos1_pjvs}; V_pos2_pjvs = {V_pos2_pjvs}')

    V_pos1_duc = [V_pos1_pjvs - V for V in dataset[filename]['data_pos1']['Vdvm']]  # DUC pos V-readings (float)
    V_pos2_duc = [V_pos2_pjvs - V for V in dataset[filename]['data_pos2']['Vdvm']]  # DUC pos V-readings (float)
    V_pos_duc = V_pos1_duc + V_pos2_duc  # Consolidate Vpos data for fitting,
    intercept_pos_a, slope_pos_a = GTC.ta.line_fit(rel_t_pos, V_pos_duc).a_b  # (ureals)
    c_pos_a = GTC.result(intercept_pos_a, 'c_pos_a')  # Adding label, so it can be identified in the budget
    m_pos_a = GTC.result(slope_pos_a, 'm_pos_a')  # Adding label, so it can be identified in the budget

    # Negative V's
    V_neg1_pjvs = dataset[filename]['data_neg1']['Vpjvs']
    V_neg2_pjvs = dataset[filename]['data_neg2']['Vpjvs']
    print(f'V_neg1_pjvs = {V_neg1_pjvs}; V_neg2_pjvs = {V_neg2_pjvs}')

    V_neg1_duc = [V_neg1_pjvs - V for V in dataset[filename]['data_neg1']['Vdvm']]  # DUC neg V-readings (float)
    V_neg2_duc = [V_neg2_pjvs - V for V in dataset[filename]['data_neg2']['Vdvm']]  # DUC neg V-readings (float)
    V_neg_duc = V_neg1_duc + V_neg2_duc  # Consolidate Vneg data for fitting,
    intercept_neg_a, slope_neg_a = GTC.ta.line_fit(rel_t_neg, V_neg_duc).a_b  # (ureals)
    c_neg_a = GTC.result(intercept_neg_a, 'c_neg_a')  # Adding label, so it can be identified in the budget
    m_neg_a = GTC.result(slope_neg_a, 'm_neg_a')  # Adding label, so it can be identified in the budget

    '''
    ------- RESULTS ------- :
    '''

    # Intercepts (+,-) both occur at t = t_av (rel_t_neg = rel_t_pos = 0):
    mean_v_a = (c_pos_a - c_neg_a) / 2
    typeBs = all_typeBs.copy()  # reset dict of type-Bs
    print(f'L166. Type Bs: {typeBs.keys()}\t ALL type Bs: {all_typeBs.keys()}')
    if 'Dataproof' in dataset[filename]['make_model'] or dataset[filename]['sn'] == '1544':
        # Scanner zero: don't include V_0 type-B
        junk = typeBs.pop('V_0')
        # Now, V_0 is not present in typeBs
        print(f'L171. Type Bs: {typeBs.keys()}')
        comb_typeBs = all_typeBs['V_f']['u_real'] + all_typeBs['V_L']['u_real'] + \
                      all_typeBs['V_C']['u_real'] + all_typeBs['V_l']['u_real']
    else:
        comb_typeBs = all_typeBs['V_f']['u_real'] + all_typeBs['V_L']['u_real'] + \
                      all_typeBs['V_C']['u_real'] + all_typeBs['V_l']['u_real'] + \
                      all_typeBs['V_0']['u_real']
    print(f"L178. Make_model: {dataset[filename]['make_model']}.\tType Bs: {typeBs.keys()}")
    mean_v = mean_v_a + comb_typeBs
    dataset[filename]['Vduc_A'] = mean_v_a  # Adding Vduc (at t_av, Type A only) to dataset
    dataset[filename]['Vduc'] = mean_v  # Adding Vduc (at t_av, Types A & B) to dataset
    mean_v_k = GTC.rp.k_factor(mean_v.df)
    mean_v_expu = mean_v_k * mean_v.u

    # Mean slope of pos and neg data:
    mean_drift_a = (m_pos_a + m_neg_a) / 2
    dataset[filename]['drift'] = mean_drift_a  # Adding mean drift to dataset

    # Predicted values at start (i.e. t = 0, NOT at t_av):
    V_pos_0_a = slope_pos_a * (0 - t_av) + intercept_pos_a
    V_neg_0_a = slope_neg_a * (0 - t_av) + intercept_neg_a

    # Thermal offset at t = 0:
    th_offset_0_a = (V_pos_0_a + V_neg_0_a) / 2
    dataset[filename]['offset_0'] = th_offset_0_a

    # Thermal offset at t_av:
    th_offset_av_a = (c_pos_a + c_neg_a) / 2
    dataset[filename]['offset_tav'] = th_offset_av_a

    print(f'\n\tPos V(t=0) = {V_pos_0_a}')
    print(f'\tNeg V(t=0) = {V_neg_0_a}')
    print(f'\tMean V (at t_av, Type A only) = {mean_v_a}')
    print(f'\tMean V (Type A & Type B, at t_av) = {mean_v}')
    print(f'\tMean drift = {mean_drift_a:3e} V/min')
    print(f'\tThermal_offset (t=0) = {th_offset_0_a:3e}')
    print(f'\tThermal_offset (t=t_av) = {th_offset_av_a:3e}\n')

    if db_write:
        # Write to "Results" table.
        # sn_2_make_model = Z_fns.SN_2_MAKE_MODEL
        headings = 'Filename,Archive,Date_Time,Make_Model,Ser_Num,Tap_Name,Tap_Value,Scanner_Ch,Power_Stat,' \
                   'Vduc,Unoise,Vcsu,Vdof,Vk,V_ExpU,' \
                   'Offset,Offset_u,Offset_df,' \
                   'Slope,Slope_u,Slope_df'
        d_t = dataset[filename]['date_time']  # data_from_filename['date_time']
        make_mod = dataset[filename]['make_model']  # sn_2_make_model[file_data['serial_num']]
        s_n = dataset[filename]['sn']
        tap_n = dataset[filename]['tap_name']  # data_from_filename['tap_name']
        tap_v = dataset[filename]['tap_V']  # data_from_filename['tap_v']
        scan_ch = dataset[filename]['scanner_ch']
        pow_stat = dataset[filename]['pow_stat']
        values = f"'{filename}','{zip_dir}','{d_t}','{make_mod}','{s_n}','{tap_n}',{tap_v},{scan_ch},{pow_stat}," \
                 f"{mean_v.x},{mean_v_a.u},{mean_v.u},{mean_v.df},{mean_v_k},{mean_v_expu}," \
                 f"{th_offset_av_a.x},{th_offset_av_a.u},{th_offset_av_a.df}," \
                 f"{mean_drift_a.x},{mean_drift_a.u},{mean_drift_a.df}"
        query = f"INSERT OR REPLACE INTO Results ({headings}) VALUES ({values});"
        # print(f"Writing query:\t{query}")
        curs.execute(query)

        # Write to “TypeB_Results” joining table:
        headings = 'Filename,Type_B_Id'
        for B_key in typeBs.keys():
            B_id = typeBs[B_key]['id']
            values = f"'{filename}',{B_id}"
            query = f"INSERT OR REPLACE INTO TypeB_Results ({headings}) VALUES ({values});"
            curs.execute(query)

    # Budget for mean_v_a:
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

# ------- COMBINED RESULT (ALL .CSV FILES)------- :
Vduc_all_A = [dataset[k]['Vduc_A'] for k in filenames]  # List of Vduc's (type A only, 1 per file)

'''
Using GTC.fn.mean() here because we want to propagate the uncertainties of the inputs through the averaging formula.
If we used GTC.ta.estimate(), that would throw away this info (and dof).
'''
Vduc_tab = GTC.result(GTC.fn.mean(Vduc_all_A) + comb_typeBs, 'Vduc')

print('\n------------------- SUMMARY ----------------------\n')
print(f'All results drawn from:\n{dataset["zip"]}')
print(f'\nMean voltage (combined) = {Vduc_tab}')

# Budget for combined results (t=t_av):
# u_components = [typeBs['V_f']['u_real'], typeBs['V_L']['u_real'], typeBs['V_0']['u_real'],
#                 typeBs['V_C']['u_real'], typeBs['V_l']['u_real']]
for item in typeBs.keys():
    print(typeBs[item])
u_components = [typeBs[item]['u_real'] for item in typeBs.keys()]  # list of ureals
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
