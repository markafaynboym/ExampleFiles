"""
Upload raw Lodasoft data from local CSVs to a shared Google Sheet.

- Authenticates using a service account via credentials.json
- Opens the target spreadsheet by URL
- Cleans each CSV to remove NaNs, infs, and whitespace
- Converts all values to strings for JSON-safe upload
- Clears and updates the target tab with fresh data

Target tabs:
- 'CRM' <- from Leads_CRM.csv
- 'LOS' <- from PipelineMetrics_LOS.csv
- 'LoanStatus' <- from LoanStatus.csv
"""

import gspread
from oauth2client.service_account import ServiceAccountCredentials
import pandas as pd
import numpy as np
import os
from gspread_formatting import *

def upload_csv_to_sheet(csv_path, tab_name, sheet_name="Mail_Data_Generation", creds_path="../../credentials.json"):

    """
    Uploads a cleaned CSV file to a specified tab in the target Google Sheet.
    
    - Authenticates with service account
    - Cleans data (NaN/inf, strip whitespace, convert to strings)
    - Clears existing content (from row 2 down)
    - Uploads headers + data in two steps
    """

    try:
        # Authenticate
        scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
        creds = ServiceAccountCredentials.from_json_keyfile_name(creds_path, scope)
        client = gspread.authorize(creds)

        # Open sheet and tab
        sheet = client.open(sheet_name)
        worksheet = sheet.worksheet(tab_name)

        # Load and clean data
        df = pd.read_csv(csv_path)
        df.replace([np.nan, np.inf, -np.inf], "", inplace=True)
        df = df.applymap(lambda x: str(x).strip())

        # Upload
        # worksheet.clear()
        worksheet.batch_clear([f"A2:Z{worksheet.row_count}"])


        #worksheet.update([df.columns.values.tolist()] + df.values.tolist())
        worksheet.update("A1", [df.columns.tolist()], value_input_option="USER_ENTERED")
        worksheet.update("A2", df.values.tolist(), value_input_option="USER_ENTERED")


        print(f"✅ Uploaded {os.path.basename(csv_path)} to '{tab_name}' tab")

    except Exception as e:
        print(f"❌ Failed to upload {csv_path} to '{tab_name}': {e}")


def import_sheet_tab_to_csv(tab_name, output_filename=None, sheet_name="Mail_Data_Generation", creds_path="../../credentials.json"):
    
    """
    Downloads all data from a specified Google Sheet tab and saves it as CSV.
    
    - Pulls entire sheet content
    - Preserves headers from row 1
    - Saves to data/processed/ folder with optional custom filename
    """
    try:
        # Authenticate
        scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
        creds = ServiceAccountCredentials.from_json_keyfile_name(creds_path, scope)
        client = gspread.authorize(creds)

        # Open sheet and tab
        sheet = client.open(sheet_name)
        worksheet = sheet.worksheet(tab_name)

        # Extract and clean data
        data = worksheet.get_all_values()
        df = pd.DataFrame(data[1:], columns=data[0])

        # Default output filename if not provided
        if output_filename is None:
            output_filename = f"{tab_name}.csv"

        # Save to CSV in data/processed/
        output_path = os.path.join("..", "..", "data", "processed", output_filename)
        df.to_csv(output_path, index=False)

        print(f"✅ Imported '{tab_name}' tab to {output_path}")
        return df

    except Exception as e:
        print(f"❌ Failed to import '{tab_name}' tab: {e}")
        return None
    



def apply_formatting_to_sheet(tab_name, sheet_name="Mail_Data_Generation", creds_path="../../credentials.json"):
    """
    Applies consistent number formatting to a Google Sheet tab.
    
    - Column A: Date (yyyy-mm-dd)
    - Columns B–E: Integer (no decimals)
    - Columns F–H: Percentage (2 decimal places)
    """
    try:
        # Authenticate
        scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
        creds = ServiceAccountCredentials.from_json_keyfile_name(creds_path, scope)
        client = gspread.authorize(creds)

        # Open sheet and tab
        sheet = client.open(sheet_name)
        worksheet = sheet.worksheet(tab_name)

        # --- FORMAT MAIL DATE AS DATE (Column A) ---
        format_cell_range(
            worksheet,
            "A2:A1000",
            CellFormat(numberFormat=NumberFormat(type="DATE", pattern="yyyy-mm-dd"))
        )

        # --- FORMAT INTEGER COLUMNS (B–E) ---
        format_cell_range(
            worksheet,
            "B2:E1000",
            CellFormat(numberFormat=NumberFormat(type="NUMBER", pattern="0"))
        )

        # --- FORMAT PERCENTAGE COLUMNS (F–H) ---
        format_cell_range(
            worksheet,
            "F2:H1000",
            CellFormat(numberFormat=NumberFormat(type="PERCENT", pattern="0.00%"))
        )

        print(f"🎨 Applied formatting to '{tab_name}'")

    except Exception as e:
        print(f"❌ Failed to format '{tab_name}': {e}")
