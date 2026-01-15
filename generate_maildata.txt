"""
This file consists of the entire maildata generation process.
It processes CRM and LOS data to classify campaigns, extract mailing dates,
and generate a comprehensive Maildata CSV file with relevant metrics.

There are also imports and exports of said files to the Google Sheets document for ODL. 

functions used in this file:
- classify_campaign(lead_campaign)
- extract_campaign_date(text)
- format_date(year, month, day)
- resolve_campaign_name(row)
- generate_calls(crm_path, los_path, total_mail_path)
- generate_maildata()
"""

import os
import pandas as pd
import numpy as np
import re
from datetime import datetime 
from gspread_formatting import *

def classify_campaign(lead_campaign):
    if pd.isna(lead_campaign) or lead_campaign.strip() == "":
        return "NONE"  # Explicitly return "NONE" for missing or blank values

    lc = lead_campaign.strip()

    if re.search(r"(?i)-A($|[^a-zA-Z]|msive| Drop \d+)", lc):
        return "Amsive"
    elif re.search(r"(?i)^CT-|^CRT-|Camber", lc):
        return "Camber"
    elif re.search(r"(?i)-M$|Monster", lc):
        return "Monster"
    elif re.search(r"(?i)^RT|-RS|Redstone", lc):
        return "Redstone"
    elif re.search(r"(?i)Amsive", lc):
        return "Amsive"
    else:
        return "OTHER"
# Function to extract Campaign mailing date
def extract_campaign_date(text):
    if pd.isna(text) or str(text).strip() == "":
        return ""

    s = str(text).strip()

    # Try MM.DD.YYYY
    match = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", s)
    if match:
        month, day, year = match.groups()
        return f"{month}/{day}/{year}"

    # Try MMDD.YYYY
    match = re.search(r"(\d{4})\.(\d{4})", s)
    if match:
        mmdd, yyyy = match.groups()
        return f"{mmdd[:2]}/{mmdd[2:]}/{yyyy}"

    # Try MM.DD.YY
    match = re.search(r"(\d{2})\.(\d{2})\.(\d{2})", s)
    if match:
        month, day, yy = match.groups()
        year = str(2000 + int(yy))
        return f"{month}/{day}/{year}"

    # Try MMDD.YY
    match = re.search(r"(\d{4})\.(\d{2})", s)
    if match:
        mmdd, yy = match.groups()
        year = str(2000 + int(yy))
        return f"{mmdd[:2]}/{mmdd[2:]}/{year}"

    # Date for missing values
    return "12/31/9999"

def format_date(year, month, day):
    try:
        dt = datetime(int(year), int(month), int(day))
        return dt.strftime("%-m/%-d/%Y")  # Unix/macOS
    except:
        return ""

def resolve_campaign_name(row):
    campaign = str(row["Lead Campaign Name"]).strip()
    source = str(row["Lead Source Name"]).strip()

    # If one is NONE and the other is OTHER - return OTHER
    if (campaign == "NONE" and source == "OTHER") or (campaign == "OTHER" and source == "NONE"):
        return "OTHER"

    # If campaign is NONE or OTHER - return source
    if campaign in ["NONE", "OTHER"] and source not in ["NONE", "OTHER", ""]:
        return source

    # If source is NONE or OTHER → return campaign
    if source in ["NONE", "OTHER"] and campaign not in ["NONE", "OTHER", ""]:
        return campaign

    # If both are valid → prioritize campaign
    return campaign

def generate_calls(crm_path, los_path, total_mail_path):
    import pandas as pd
    import os

    # Load data
    df_crm = pd.read_csv(crm_path)
    df_los = pd.read_csv(los_path)
    df_totalmail = pd.read_csv(total_mail_path)

    # --- Normalize CRM and LOS Data ---

    # Create 'Name' columns
    df_crm["Name"] = df_crm["Last Name"].str.strip() + ", " + df_crm["First Name"].str.strip()
    # Rename LOS columns for consistency
    df_los.rename(columns={"Borrower": "Name", "primaryRoleContact": "Loan Officer"}, inplace=True)

    # Map Lead Campaign from CRM to LOS data
    mapping = (
        df_crm[["Lead Source", "Lead Campaign"]]
        .drop_duplicates(subset="Lead Source", keep="first")
        .set_index("Lead Source")["Lead Campaign"]
    )

    df_los["Lead Campaign"] = df_los["leadSource"].map(mapping)

    # --- Campaign Classification and Date Extraction ---

    # Get Campaign name and date from CRM
    df_crm["Lead Campaign Name"] = df_crm["Lead Campaign"].apply(classify_campaign)
    df_crm["Lead Source Name"] = df_crm["Lead Source"].apply(classify_campaign)
    df_crm["Campaign Name"] = df_crm.apply(resolve_campaign_name, axis=1)

    df_crm["Lead Campaign Date"] = df_crm["Lead Campaign"].apply(extract_campaign_date)
    df_crm["Lead Source Date"] = df_crm["Lead Source"].apply(extract_campaign_date)
    df_crm["Mail Date"] = pd.to_datetime(
        df_crm[["Lead Campaign Date", "Lead Source Date"]].min(axis=1), errors="coerce"
    )

    # Get Campaign name and date from LOS
    df_los["Campaign Name"] = df_los["Lead Campaign"].apply(classify_campaign)
    df_los["Mail Date"] = pd.to_datetime(
        df_los["Lead Campaign"].apply(extract_campaign_date), errors="coerce"
    )

    # --- Format Loan Officer and Call Dates ---

    # Rename columns for name alignment
    df_crm["Loan Officer"] = (
        df_crm["Lead Contact"]
        .astype(str)
        .str.strip()
        .str.extract(r"^\s*(.*?),\s*(.*?)\s*$")
        .apply(lambda x: f"{x[1]} {x[0]}" if pd.notna(x[0]) and pd.notna(x[1]) else "", axis=1)
    )

    # Parse Call Dates
    df_crm["Call Date"] = pd.to_datetime(df_crm["Created On"].astype(str).str[:10], errors="coerce")
    df_los["Call Date"] = pd.to_datetime(df_los["Date Created / Date File Updated"].astype(str).str[:10], errors="coerce")

    clean_los_path = os.path.join("..", "..", "data", "processed", "Pipeline_clean.csv")
    df_los.to_csv(clean_los_path, index=False)

    # Clean columns

    cols_to_keep = ["Name", "Campaign Name", "Mail Date", "Loan Officer", "Call Date", "Lead Campaign"]
    df_crm_clean = df_crm[cols_to_keep].copy()
    df_los_clean = df_los[cols_to_keep].copy()

    # Combine CRM and LOS
    df_calls = pd.concat([df_crm_clean, df_los_clean], ignore_index=True)

    # --- Merge with Mail Totals ---

    # Merge with mail totals
    df_totalmail.rename(columns={"Campaign Source": "Campaign Name"}, inplace=True)
    df_totalmail["Mail Date"] = pd.to_datetime(df_totalmail["Mail Date"], errors="coerce")

    # Ensure both sides of merge have datetime64[ns] Mail Date
    df_calls["Mail Date"] = pd.to_datetime(df_calls["Mail Date"], errors="coerce")

    df_calls_total = df_calls.merge(df_totalmail, on=["Campaign Name", "Mail Date"], how="left")
    df_calls_total.sort_values(by=["Campaign Name", "Mail Date"], inplace=True)
    # Export
    output_path = os.path.join("..", "..", "data", "processed", "Calls.csv")
    df_calls_total.to_csv(output_path, index=False)
    print("✅ Calls.csv created at ../../data/processed")

def generate_maildata():
    # Define base path to raw data
    raw_dir = os.path.join("..", "..", "data", "raw")
    processed_dir = os.path.join("..", "..", "data", "processed")

    # --- Load input file paths ---
    crm_path = os.path.join(raw_dir, "Leads_CRM.csv")
    los_path = os.path.join(raw_dir, "Pipeline.csv")
    totalmail_path = os.path.join(processed_dir, "Total_Mail_Count.csv")
    locks_path = os.path.join(raw_dir, "ClientandCompDetails.xlsx")
    # Load lock data 
    df_locks = pd.read_excel(locks_path)

    # Generate calls df
    generate_calls(
        crm_path=crm_path,
        los_path=los_path,
        total_mail_path=totalmail_path
    )

    calls_path = os.path.join(processed_dir, "Calls.csv")
    df_calls = pd.read_csv(calls_path)

    # --- Clean and standardize datasets ---
    df_calls["Full Name"] = (
    df_calls["Name"]
    .astype(str)
    .str.extract(r"^\s*(.*?),\s*(.*?)\s*$")  # Extract Last and First
    .apply(lambda x: f"{x[1].strip().title()} {x[0].strip().title()}" if pd.notna(x[0]) and pd.notna(x[1]) else "", axis=1)
    )

    # Ensure date fields are datetime and filter for dates after 
    df_calls["Mail Date"] = pd.to_datetime(df_calls["Mail Date"], errors="coerce")  
    df_locks = df_locks[df_locks['Full Name'].notna() & (df_locks['Full Name'].str.strip() != "")]

    df_locks["Date Locked"] = pd.to_datetime(df_locks["Date Locked"], errors="coerce")
    df_locks["Date Funded"] = pd.to_datetime(df_locks["Date Funded"], errors="coerce")

    df_locks["Full Name"] = df_locks["Full Name"].astype(str).str.strip().str.title()

    df_locks["Campaign Name"] = df_locks["Campaign"].apply(classify_campaign)
    df_locks["Mail Date"] = df_locks["Campaign"].apply(extract_campaign_date)

    output_path = "../../data/processed/Locks.xlsx"
    df_locks.to_excel(output_path, index=False)

    # --- Aggregate lock/fundings counts by campaign and mail date ---
    locks_summary = (
        df_locks
        .groupby(["Campaign Name", "Mail Date"], as_index=False)
        .agg(Locks=("Loan Number", "count"))
    )

    fundings_summary = (
        df_locks[df_locks["Date Funded"].notna()]
        .groupby(["Campaign Name", "Mail Date"], as_index=False)
        .agg(Fundings=("Loan Number", "count"))
    )

    campaign_stats = pd.merge(
        locks_summary,
        fundings_summary,
        on=["Campaign Name", "Mail Date"],
        how="left"
    ).fillna({"Fundings": 0})

    df_calls_summary = (
        df_calls
        .groupby(["Campaign Name", "Mail Date", "Total Mail Pieces"], as_index=False)
        .agg(Calls=("Name", "count"))
    )

    df_calls_summary["Mail Date"] = pd.to_datetime(df_calls_summary["Mail Date"], errors="coerce")
    campaign_stats["Mail Date"] = pd.to_datetime(campaign_stats["Mail Date"], errors="coerce")

    Maildata = df_calls_summary.merge(campaign_stats, on=['Campaign Name', 'Mail Date'], how='left')    
    Maildata.sort_values(by=["Campaign Name", "Mail Date"], inplace=True)
    
    # Ensure numeric columns are filled with 0 where missing
    Maildata["Calls"] = Maildata["Calls"].fillna(0)
    Maildata["Locks"] = Maildata["Locks"].fillna(0)
    Maildata["Fundings"] = Maildata["Fundings"].fillna(0)
    Maildata["Total Mail Pieces"] = Maildata["Total Mail Pieces"].fillna(0)

    # Convert to integer for consistency
    Maildata["Calls"] = Maildata["Calls"].astype(int)
    Maildata["Locks"] = Maildata["Locks"].astype(int)
    Maildata["Fundings"] = Maildata["Fundings"].astype(int)
    Maildata["Total Mail Pieces"] = Maildata["Total Mail Pieces"].astype(int)

    # Response Rate = Calls / Total Mail Pieces
    Maildata["Response Rate"] = np.where(
        Maildata["Total Mail Pieces"] > 0,
        Maildata["Calls"] / Maildata["Total Mail Pieces"],
        0
    ).round(4)

    # Call to Lock = Locks / Calls
    Maildata["Call to Lock"] = np.where(
        Maildata["Calls"] > 0,
        Maildata["Locks"] / Maildata["Calls"],
        0
    ).round(4)

    # Lock to Fund = Fundings / Locks
    Maildata["Lock to Fund"] = np.where(
        Maildata["Locks"] > 0,
        Maildata["Fundings"] / Maildata["Locks"],
        0
    ).round(4)

    Maildata = Maildata[
        Maildata["Campaign Name"].str.contains("Amsive|Camber|Synergy", case=False, na=False)
    ]

    numeric_cols = [
    "Total Mail Pieces",
    "Calls",
    "Locks",
    "Fundings",
    "Response Rate",
    "Call to Lock",
    "Lock to Fund"
    ]

    # Convert to numeric, coercing bad values to NaN
    Maildata[numeric_cols] = Maildata[numeric_cols].apply(
        pd.to_numeric, errors="coerce"
    )

    # Optional: replace NaN with 0 if you want clean integers/floats
    Maildata[numeric_cols] = Maildata[numeric_cols].fillna(0)

    Maildata["Mail Date"] = pd.to_datetime(Maildata["Mail Date"], errors="coerce")

    Maildata = Maildata[Maildata["Mail Date"] > "2025-05-01"]

    print("✅ Generated MailData")
    Maildata["Total Mail Pieces"] = Maildata["Total Mail Pieces"].fillna(0).astype(int)
    Maildata_path = os.path.join("..", "..", "data", "processed", "Maildata.csv")
    # upload_csv_to_sheet("../../data/processed/Maildata.csv", "MailData_Coded")
    Maildata =  Maildata.loc[:, ~ Maildata.columns.str.contains("^Unnamed")]

    Maildata.to_csv(Maildata_path, index=False)
    return Maildata
