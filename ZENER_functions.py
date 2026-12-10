import zipfile as zf
import zipp  # Needed because of issue 44638 in zipfile.Path
import datetime as dt
import sqlite3
import os

DT_FMT = '%Y-%m-%d %H:%M:%S'
# DB_DIR = (r'C:\Users\t.lawson\Callaghan Innovation\ORG-MSL [MSL] - Electricity\Ongoing\'
#           r'DCVolt\01 PJVS\04 Measurements\ZENER.db')
DB_DIR = r'DCVolt\01 PJVS\04 Measurements\ZENER.db'
DC_CHK_STATUS = {'FALSE': 1, 'TRUE': 0}
POW_STAT = {'ON': 1, 'OFF': 0, 'RF': -1, 'only': -1}
SN_2_MAKE_MODEL = {'5103': 'Fluke 732B',
                   '5203': 'Fluke 732B',
                   '5303': 'Fluke 732B',
                   '5403': 'Fluke 732B',
                   '5003': 'Fluke 732A',
                   '3010': 'Fluke 732C',
                   '2I18': 'Transmille 3310A',  # U3212I18
                   '3I18': 'Transmille 3310A',  # U3213I18
                   '1544': 'Dataproof 320B'
                   }
SCANNER_MK_MOD_ALIASES = ('DP320 short', 'DataProof 320B')


def db_connect():
    # Connect to ZENER database:
    # This makes the code user-agnostic:
    ongoing_path = input("Full path for Electrical 'Ongoing' directory: ")
    full_db_path = os.path.join(ongoing_path, DB_DIR)
    db_connection = sqlite3.connect(full_db_path)
    return db_connection


def parse_filename(s):
    """
    This function extracts preliminary info, contained in the run's filename, to aid the user
    to select appropriate data files.
    Parses a filename string and returns a dictionary holding zener reference info.
    :param s: (string) A .csv path/filename holding raw ZENERcal results. Each filename is of the form:
               'ssss_TTT_VVV_yymmdd-HHSS' where 'ssss' is the serial-number;
               'TTT' is the tap name; 'VVV' is the tap voltage and 'yymmdd-HHSS' is the date:
                (year, month, date, hour, second).
                NOTE: The ZENERcal user must avoid using '_'s within descriptors for serial
                numbers or tap names as this character is reserved as a delimiter!
    :return: (dict) Keys: serial number, tap name.
    """
    file_info = {}  # dict to hold file info
    path_components = s.split('/')  # s = path_1/path_2/filename
    filename = path_components[-1]
    f_parts = filename.split('_')  # [<sn>,<tap>,<tap-V>,<datetime>]
    file_info['serial_num'] = f_parts[0]  # [-4:]  # last 4 chars
    if len(f_parts) > 4:  # This is a scanner channel zero (tap name includes '_'!)
        file_info['tap_name'] = '-'.join(f_parts[1:3])
    else:  # Typical zener reference
        file_info['tap_name'] = f_parts[1]  # Exactly as it appears in the filename
    return file_info


def select_raw_files(zip_archive):
    """
    Display a list of available [serial num, tap] combinations, derived from .csv files.
    Compile a nested dictionary containing lists of files keyed by serial num, then tap.
    Prompt the user to select a subset of .csv files, based on [serial num, tap] choice.
    NOTE: The serial number and tap_name determined here is for display only and is NOT
    passed on to the calling function!
    :param zip_archive: a zipfile archive object
    :return: list of strings (filepaths)
    """
    filedict = {}
    ser_nums = []
    taps = []
    for item in zip_archive.namelist():  # list of all archived items
        if item.endswith('.csv'):  # Restrict to .csv (not .ini)
            info_from_filename = parse_filename(item)
            ser_num = info_from_filename['serial_num']
            tap_name = info_from_filename['tap_name']
            ser_nums.append(ser_num)
            taps.append(tap_name)
            print(f'Serial num = {ser_num}. Tap name = {tap_name}')

            (filedict.setdefault(f'{ser_num}', {}))  # Create this s/n entry (points to dict) if absent.
            (filedict[ser_num].setdefault(f'{tap_name}', []))  # Create this tap entry (points to list) if absent.
            filedict[ser_num][tap_name].append(item)  # accumulate filenames for this [s/n,tap].

    print('')
    for sn in filedict.keys():  # Display all sn/tap choices
        print(f'{sn}:\t', end='')
        for tap in filedict[sn].keys():
            n = len(filedict[sn][tap])
            print(f'{tap} ({n} files),\t ', end='')
        print('')  # Ensure subsequent prints are on a new line

    print('\nThe above provisional serial names / tap names are derived from the filename and may change before'
          ' uploading to the database.')
    print('\nOnly files relating to the same [s/n, tap] combination can be analysed together.')
    sn = tap = None
    while True:
        sn = input('Enter duc serial num: ')  # request user input for sn and tap_name
        tap = input('Enter duc tap name: ')
        if sn not in ser_nums or tap not in taps:
            print('Not a valid serial number or tap name. Try again!')
        else:
            break

    filelist = filedict[sn][tap]  # generate file list from user input.
    print(f'\nFiles to analyse:\n{filelist}')
    return filelist


def fix_tap_name(name):
    if 'zero' in name:
        ch_num = int(name.split('_')[0].lstrip('ch'))
        return f'ch{ch_num:02d}'
    elif 'Channel' in name:
        ch_num = int(name.split('_')[1].rstrip('*:'))
        return f'ch{ch_num:02d}'
    else:
        return name.rstrip(':')


def read_raw_data():
    """
    Read-in raw data from a zip archive as a nested dict keyed by filename with a sub-dict as the value.
    Each sub-dict contains four dict items: 'data_pos1', 'data_neg1', 'data_pos2' and 'data_neg2'
    Each of these has the following structure:
        {'Vpjvs': <float>>, 't': [<list of floats>], 'Vdvm': [<list of floats>]}.
    In addition, the following values are stored:
    'zip', 'date_time', 'make_model', 'sn', 'tap_name', 'tap_V', scanner_ch', 'pow_stat',

    :return: A dict containing all raw V-readings, keyed by filename, for one or more files.
    """

    zip_dir = input('Enter file path for zip archive (upto & including ".zip"):\n')
    all_data = {'zip': zip_dir}  # Contains all data for each of several.csv files
    zip_arch = zf.ZipFile(zip_dir, 'r')  # Create a zipfile archive object, to access zip'd files
    file_list = select_raw_files(zip_arch)  # A list of .csv file names for one sn/tap combo.

    block_keys = {1: 'data_pos1', 2: 'data_neg1', 3: 'data_pos2', 4: 'data_neg2'}  # To assign data to correct block

    for file in file_list:
        # Update all_data dict (showing overall data structure):
        all_data[file] = {'date_time': '', 'make_model': '', 'sn': '', 'tap_name': '', 'tap_V': 0,
                          'scanner_ch': 0, 'pow_stat': 0,
                          'data_pos1': {'Vpjvs': 0.0, 'DC_chk_slope': 0.0, 'DC_chk_OK': '',
                                        'pol': 1, 't': [], 'Vdvm': []},
                          'data_neg1': {'Vpjvs': 0.0, 'DC_chk_slope': 0.0, 'DC_chk_OK': '',
                                        'pol': -1, 't': [], 'Vdvm': []},
                          'data_pos2': {'Vpjvs': 0.0, 'DC_chk_slope': 0.0, 'DC_chk_OK': '',
                                        'pol': 1, 't': [], 'Vdvm': []},
                          'data_neg2': {'Vpjvs': 0.0, 'DC_chk_slope': 0.0, 'DC_chk_OK': '',
                                        'pol': -1, 't': [], 'Vdvm': []}
                          }  # 1 record (file)
        path = zipp.Path(zip_arch, at=file)  # zipp.Path object needed to read raw data as TEXT (not bytes)
        lines_list = path.read_text(encoding='latin_1').split('\n')  # NOTE: latin_1 encoding! (not ascii or UTF-8!)
        # Each item in lines_list is a string representing each row.
        # Each comma-separated sub-string in a 'row string' represents a cell value.

        # date_time:
        time_str = lines_list[0].split(',')[1]  # Cell B1 of csv file
        timestamp_dt = dt.datetime.strptime(time_str, '%d/%m/%Y %I:%M:%S %p')
        all_data[file]['date_time'] = dt.datetime.strftime(timestamp_dt, DT_FMT)

        # make, model, sn:
        make_model_sn = lines_list[1].split('|')  # Cell A2 of csv file
        make = make_model_sn[0].strip()
        model = make_model_sn[1].strip().split()[0]
        make_model = ' '.join([make, model])
        if make_model in SCANNER_MK_MOD_ALIASES:
            make_model = 'DataProof 320B'  # Consistent name for scanner
        all_data[file]['make_model'] = make_model
        sn = make_model_sn[2].strip()
        if make_model == 'DataProof 320B':
            sn = '1544'  # This is the only scanner of this type we use.
        all_data[file]['sn'] = sn

        # tap_name, tap_V:
        # Note that the tap name in cell A3 of the csv file uses a '.' for decimal separator
        # (unlike the ',' in the filename).
        row3 = lines_list[2].split(',')  # tap name & voltage
        tap_v = float(row3[1].rstrip(' V'))  # cell B3 of csv file
        all_data[file]['tap_V'] = tap_v
        tap_name = fix_tap_name(row3[0])  # cell A3 of csv file
        if 'tap' in tap_name:
            tap_name = f'{tap_v}V'  # Rename non-descriptive calibrator tap after the output voltage setting.
        all_data[file]['tap_name'] = tap_name

        # scanner ch:
        row4 = lines_list[3].split(',')
        scan_ch = int(row4[1].split('-')[1].lstrip('Ch.'))
        all_data[file]['scanner_ch'] = scan_ch

        # Power status:
        row7 = lines_list[6].split(',')
        pow_stat = POW_STAT[row7[1].split(' ')[-1]]  # 'ON'=1, 'OFF'=0, (-1, otherwise)
        all_data[file]['pow_stat'] = pow_stat

        # Read raw data here:
        reversal_block_count = rev_block = 0  # set or reset for each file
        for line in lines_list:  # List of strings (lines from .csv file)
            row = line.split(',')  # List of individual items (equivalent to individual cell entries of one .csv row)
            if len(row) <= 2:  # Skip header and empty rows
                continue
            if row[0].startswith('Vpjvs='):  # Update on each 'polarity block'
                reversal_block_count += 1
                rev_block = block_keys[reversal_block_count]
                all_data[file][rev_block]['Vpjvs'] = float(row[0].split('=')[1].strip(' V'))
                all_data[file][rev_block]['DC_chk_slope'] = float(row[1].split('=')[1].strip(' µV/mA'))  # [uV/mA]
                all_data[file][rev_block]['DC_chk_OK'] = DC_CHK_STATUS[row[2].split('=')[1]]  # 'FALSE'=1, 'TRUE'=0
                continue
            if row[1] in ('1', '-1'):  # A row in a block of actual data
                all_data[file][rev_block]['t'].append(float(row[0]))  # timestamp (minutes)
                all_data[file][rev_block]['pol'] = int(row[1])
                all_data[file][rev_block]['Vdvm'].append(float(row[2]))  # DVM reading
                continue
            if row[0] == 'RESULTS LINE':
                break  # Nothing useful beyond this row

    return all_data, file_list, zip_dir
