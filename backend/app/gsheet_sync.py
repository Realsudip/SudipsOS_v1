import os
from datetime import datetime
from typing import Optional
import gspread
from google.oauth2.service_account import Credentials

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]
CREDS_PATH = os.path.abspath("./google_credentials.json")


def _get_spreadsheet():
    sheet_url = os.getenv("GOOGLE_SHEET_URL", "").strip()
    if not sheet_url or not os.path.exists(CREDS_PATH):
        return None
    creds = Credentials.from_service_account_file(CREDS_PATH, scopes=SCOPES)
    client = gspread.authorize(creds)
    if sheet_url.startswith("http"):
        return client.open_by_url(sheet_url)
    return client.open_by_key(sheet_url)


def sync_vehicle_and_followup_to_gsheet(
    reg_normalized: str,
    owner_name: Optional[str] = None,
    address: Optional[str] = None,
    comment: Optional[str] = None,
    interest_status: Optional[str] = None,
    next_followup: Optional[str] = None,
    deal_status: Optional[str] = None,
    tax_valid_upto: Optional[str] = None,
    insurance_valid_upto: Optional[str] = None,
    verification_status: Optional[str] = None,
    user_name: str = "Sudip",
    append_log: bool = True,
) -> dict:
    ss = _get_spreadsheet()
    if not ss:
        return {"synced": False, "reason": "Missing GOOGLE_SHEET_URL or google_credentials.json"}

    ws = ss.worksheet("Sheet1")
    headers = ws.row_values(1)
    col_idx = {h.strip().upper(): i + 1 for i, h in enumerate(headers)}

    reg_col = col_idx.get("REG NO", 2)
    all_regs = ws.col_values(reg_col)

    target_row = None
    for row_num, val in enumerate(all_regs[1:], start=2):
        clean = "".join(ch for ch in str(val).upper() if ch.isalnum())
        if clean == reg_normalized:
            target_row = row_num
            break

    now_str = datetime.now().strftime("%d-%m-%Y %H:%M:%S")
    updates = []

    def queue_cell(col_name: str, value):
        c = col_idx.get(col_name)
        if c and value not in (None, ""):
            updates.append(gspread.Cell(target_row, c, str(value)))

    if target_row:
        queue_cell("NAME", owner_name)
        queue_cell("ADDRESS", address)
        queue_cell("COMMENT", comment)
        queue_cell("INTEREST STATUS", interest_status)
        queue_cell("NEXT FOLLOWUP", next_followup)
        queue_cell("LAST FOLLOWUP", now_str if comment else None)
        queue_cell("DEAL STATUS", deal_status)
        queue_cell("TAX VALID UNTIL", tax_valid_upto)
        queue_cell("INSURANCE VALID UNTIL", insurance_valid_upto)
        queue_cell("VEHICLE VERIFICATION STATUS", verification_status)
        if updates:
            ws.update_cells(updates, value_input_option="USER_ENTERED")

    # Also append to FOLLOWUP_LOG tab if a note/interaction was logged
    if append_log and comment:
        try:
            log_ws = ss.worksheet("FOLLOWUP_LOG")
            next_log_id = len(log_ws.col_values(1))
            seller_id = ws.cell(target_row, col_idx.get("ID", 1)).value if target_row else reg_normalized
            log_ws.append_row(
                [
                    next_log_id,
                    seller_id,
                    datetime.now().strftime("%Y-%m-%d %H:%M"),
                    comment,
                    interest_status or "",
                    deal_status or "FOLLOW-UP",
                    next_followup or "",
                    user_name,
                ],
                value_input_option="USER_ENTERED",
            )
        except Exception as e:
            print("FOLLOWUP_LOG append skipped:", e)

    return {"synced": True, "updated_row": target_row}
