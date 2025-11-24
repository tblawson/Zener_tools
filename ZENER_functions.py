import zipfile as zf
import zipp  # Needed because of issue 44638 in zipfile.Path
import datetime as dt
import sqlite3


DIR = 'C:/Users/t.lawson/Callaghan Innovation/ORG-MSL [MSL] - Electricity/Quality/TECHPROC/' \
      'E046- NZ DCV including JV/Traceability'

RAW_DIR = 'C:/Users/t.lawson/Callaghan Innovation/ORG-MSL [MSL] - Electricity/Ongoing/DCVolt/01 PJVS/04 Measurements/' \
          'ZENERcal/ZENERcal_data/zener/2024_11(Nov.)/19_(Tue)/RAW-data-241119-0823.zip/2024_11(Nov.)/19_(Tue)/'

ZIP_DIR ='C:/Users/t.lawson/Callaghan Innovation/ORG-MSL [MSL] - Electricity/Ongoing/DCVolt/01 PJVS/04 Measurements/' \
          'ZENERcal/ZENERcal_data/zener/2024_11(Nov.)/19_(Tue)/RAW-data-241119-0823.zip'

DC_CHK_STATUS = {'FALSE': 1, 'TRUE': 0}
POW_STAT = {'ON': 1, 'OFF': 0, 'RF': -1}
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


def fix_scanner_tap_name(token_lst):
    ch_num = int(token_lst[1].lstrip('ch'))
    return f'ch{ch_num:02d}'

def parse_filepath(filepath):
    """
    Parse filepath for Serial num, tap name
    :param filepath: (string) e.g.: '2024_06(Jun.)/07_(Fri)/5103_10V_10V_240607-0915.csv' or
    2024_11(Nov.)/14_(Thu)/'1544_ch1_zero_0V_241114-1154.csv'
    :return: (serial num, tap_name), e.g.: ('5103', '10V')
    """
    file = filepath.split('/')[-1]  # E.g.: '5103_10V_10V_240607-0915.csv' or '1544_ch1_zero_0V_241114-1154.csv'
    fileparts = file.split('_')  # E.g.: ['5103', '10V', '10V' '240607-0915.csv']
    ser_num = fileparts[0]
    if fileparts[2] == 'zero' or fileparts[3] == '0V':  # Scanner zero measurements
        tap_name = fix_scanner_tap_name(fileparts)  # E.g.: 'ch1_zero' --> 'ch01'
        # tap_name = '-'.join(fileparts[1:3])
    else:
        tap_name = fileparts[1]
    return ser_num, tap_name


def select_raw_files(zip_archive):
    """
    Display a list of available [serial num, tap] combinations, derived from .csv files. Compile a nested dictionary
    containing lists of files keyed by serial num, then tap.
    Prompt the user to select a subset of .csv files, based on [serial num, tap] choice.
    :param zip_archive: a zipfile archive object
    :return: list of strings
    """
    filedict = {}
    ser_nums = []
    taps = []
    for item in zip_archive.namelist():  # list of all archived items
        if item.endswith('.csv'):  # Restrict to .csv (not .ini)
            ser_num, tap_name = parse_filepath(item)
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


def read_raw_data():
    """
    Read-in raw data from a zip archive as a dict.
    Each dict value is a dict with two items: 'data_pos' and 'data_neg'.
    The value of each of these is another lower-level dict with the following structure:
        {'Vpjvs': <float>>, 't': [<list of floats>], 'Vdvm': [<list of floats>]}

    :return: A dict containing all raw V-readings, keyed by filename, for one or more files.
    """

    zip_dir = input('Enter file path for zip archive:\n')
    all_data = {'zip': zip_dir}  # Contains all data for each of several.csv files
    zip_arch = zf.ZipFile(zip_dir, 'r')  # Create a zipfile archive object, to access zip'd files
    file_list = select_raw_files(zip_arch)  # A list of .csv file names

    block_keys = {1: 'data_pos1', 2: 'data_neg1', 3: 'data_pos2', 4: 'data_neg2'}  # To assign data to correct block
    for file in file_list:
        path = zipp.Path(zip_arch, at=file)  # zipp.Path object needed to read raw data as TEXT (not bytes)
        lines_list = path.read_text(encoding='latin_1').split('\n')  # NOTE: latin_1 encoding! (not ascii or UTF-8!)
        # Each item in lines_list is a string representing each row.
        # Each comma-separated sub-string in a 'row string' represents a cell value.
        make_model_sn = lines_list[1].split('|')  # Cell A2
        # print(f'\nmake_model_sn: {lines_list}')
        make = make_model_sn[0].strip()
        model = make_model_sn[1].strip().split()[0]
        make_model = ' '.join([make, model])
        sn = make_model_sn[2].strip()
        all_data[file] = {'make_model': make_model, 'sn': sn, 'scanner_ch': 0, 'pow_stat': 0,
                          'data_pos1': {'Vpjvs': 0.0, 'DC_chk_slope': 0.0, 'DC_chk_OK': '',
                                        'pol': 1, 't': [], 'Vdvm': []},
                          'data_neg1': {'Vpjvs': 0.0, 'DC_chk_slope': 0.0, 'DC_chk_OK': '',
                                        'pol': -1, 't': [], 'Vdvm': []},
                          'data_pos2': {'Vpjvs': 0.0, 'DC_chk_slope': 0.0, 'DC_chk_OK': '',
                                        'pol': 1, 't': [], 'Vdvm': []},
                          'data_neg2': {'Vpjvs': 0.0, 'DC_chk_slope': 0.0, 'DC_chk_OK': '',
                                        'pol': -1, 't': [], 'Vdvm': []}
                          }  # 1 record / file
        reversal_block_count = rev_block = 0  # set or reset for each file
        for line in lines_list:  # List of strings (lines from .csv file)
            row = line.split(',')  # List of individual items (equivalent to individual cell entries of one .csv row)
            if len(row) <= 2:  # Skip header and empty rows
                if row[0] == 'Scanner channel:':  # ... except these!
                    all_data[file]['scanner_ch'] = int(row[1].split('-')[1].strip('Ch.'))
                if row[0] == 'Zener power:':  # Possible values: 'POWER ON', 'POWER OFF', 'RF', 'no RF'
                    all_data[file]['pow_stat'] = POW_STAT[row[1].split(' ')[-1]]  # 'ON'=1, 'OFF'=0
                continue
            if row[0].startswith('Vpjvs='):  # Update on each 'polarity block'
                reversal_block_count += 1
                rev_block = block_keys[reversal_block_count]
                all_data[file][rev_block]['Vpjvs'] = float(row[0].split('=')[1].strip(' V'))
                all_data[file][rev_block]['DC_chk_slope'] = float(row[1].split('=')[1].strip(' µV/mA'))  # [uV/mA]
                all_data[file][rev_block]['DC_chk_OK'] = DC_CHK_STATUS[row[2].split('=')[1]]  # 'FALSE'=1, 'TRUE'=0
                continue
            if row[1] in ['1', '-1']:  # A row in a block of actual data
                all_data[file][rev_block]['t'].append(float(row[0]))  # timestamp (minutes)
                all_data[file][rev_block]['pol'] = int(row[1])
                all_data[file][rev_block]['Vdvm'].append(float(row[2]))  # DVM reading
                continue
            if row[0] == 'RESULTS LINE':
                break  # Nothing useful beyond this row

    return all_data, file_list, zip_dir


def parse_filename(s):
    """
    This function extracts all available info, contained in the run's filename.
    Parses a filename string and returns a dictionary holding zener reference info.
    :param s: (string) A .csv filename holding raw ZENERcal results. Each filename is of the form:
               'ssss_TTT_VVV_yymmdd-HHSS' where 'ssss' is the last 4 digits of the zener serial-number;
               'TTT' is the tap name; 'VVV' is the tap voltage and 'yymmdd-HHSS' is the date:
                (year, month, date, hour, second).
                NOTE: The ZENERcal user must avoid using '_'s within descriptors for serial numbers or tap names
                as this character is reserved as a delimiter between types of information!
    :return: (dict) A dictionary that holds the serial number, tap name, tap voltage and date-time.
    """
    file_data = {}  # dict to hold file info
    path_components = s.split('/')  # s = path_1/path_2/filename
    filename = path_components[-1]
    filename_components = filename.split('_')  # =[<sn>,<tap>,<tap-V>,<datetime>]
    file_data['serial_num'] = filename_components[0][-4:]  # last 4 chars
    if filename_components[2] == 'zero':  # This is a scanner channel zero (tap name includes '_'!)
        ch_num = int(filename_components[1].lstrip('ch'))
        file_data['tap_name'] = f'ch{ch_num:02d}'  # '-'.join(filename_components[1:3])
        tap_v_str = filename_components[3]
        timestamp = dt.datetime.strptime(filename_components[4].rstrip('.csv'), '%y%m%d-%H%M')
    elif filename_components[1] == 'tap1':
        # Set tap_name to match tap-voltage string
        file_data['tap_name'] = filename_components[2]
    else:  # Typical zener reference
        file_data['tap_name'] = filename_components[1]
        tap_v_str = filename_components[2]
        timestamp = dt.datetime.strptime(filename_components[3].rstrip('.csv'), '%y%m%d-%H%M')
    file_data['tap_v'] = float(tap_v_str.rstrip('V').replace(',', '.'))
    file_data['date_time'] = timestamp  # String representation of a datetime object
    return file_data


def db_connect():
    # Connect to Resistors database:
    db_path = r'C:\Users\t.lawson\Callaghan Innovation\ORG-MSL [MSL] - ' \
                  r'Electricity\Ongoing\DCVolt\01 PJVS\04 Measurements\ZENER.db'
    db_connection = sqlite3.connect(db_path)
    return db_connection
