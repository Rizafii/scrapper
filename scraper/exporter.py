"""
Excel Exporter Module
Export data scraping ke file Excel dengan formatting profesional.
"""

import os
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import (
    Font, PatternFill, Alignment, Border, Side, numbers
)
from openpyxl.utils import get_column_letter


class ExcelExporter:
    """Export data bisnis ke file Excel (.xlsx) dengan formatting."""

    # Definisi kolom
    COLUMNS = [
        {"key": "no", "header": "No", "width": 6},
        {"key": "nama", "header": "Nama Bisnis", "width": 30},
        {"key": "kategori", "header": "Kategori", "width": 20},
        {"key": "alamat", "header": "Alamat", "width": 40},
        {"key": "telepon", "header": "Telepon", "width": 20},
        {"key": "website", "header": "Website", "width": 30},
        {"key": "instagram", "header": "Instagram", "width": 22},
        {"key": "rating", "header": "Rating", "width": 10},
        {"key": "total_review", "header": "Total Review", "width": 14},
        {"key": "jam_buka", "header": "Jam Buka", "width": 25},
    ]

    def __init__(self, output_dir="output"):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

    def export(self, data, keyword, city):
        """
        Export data ke file Excel.

        Args:
            data: List of dict berisi data bisnis
            keyword: Keyword pencarian
            city: Kota pencarian

        Returns:
            Path ke file Excel yang dihasilkan
        """
        wb = Workbook()
        ws = wb.active
        ws.title = "Data UMKM"

        # ===== STYLES =====
        # Header style
        header_font = Font(
            name="Calibri", bold=True, size=11, color="FFFFFF"
        )
        header_fill = PatternFill(
            start_color="2563EB", end_color="2563EB", fill_type="solid"
        )
        header_alignment = Alignment(
            horizontal="center", vertical="center", wrap_text=True
        )

        # Data styles
        data_font = Font(name="Calibri", size=10)
        data_alignment = Alignment(
            vertical="center", wrap_text=True
        )
        center_alignment = Alignment(
            horizontal="center", vertical="center"
        )

        # Alternating row fills
        fill_odd = PatternFill(
            start_color="F8FAFC", end_color="F8FAFC", fill_type="solid"
        )
        fill_even = PatternFill(
            start_color="FFFFFF", end_color="FFFFFF", fill_type="solid"
        )

        # Border style
        thin_border = Border(
            left=Side(style="thin", color="E2E8F0"),
            right=Side(style="thin", color="E2E8F0"),
            top=Side(style="thin", color="E2E8F0"),
            bottom=Side(style="thin", color="E2E8F0"),
        )

        # ===== TITLE ROW =====
        title_font = Font(name="Calibri", bold=True, size=14, color="1E40AF")
        ws.merge_cells(start_row=1, start_column=1,
                       end_row=1, end_column=len(self.COLUMNS))
        title_cell = ws.cell(row=1, column=1)
        title_cell.value = f"Data UMKM - {keyword.title()} di {city.title()}"
        title_cell.font = title_font
        title_cell.alignment = Alignment(horizontal="center", vertical="center")

        # Subtitle
        subtitle_font = Font(name="Calibri", size=10, color="64748B", italic=True)
        ws.merge_cells(start_row=2, start_column=1,
                       end_row=2, end_column=len(self.COLUMNS))
        sub_cell = ws.cell(row=2, column=1)
        sub_cell.value = (
            f"Diambil pada: {datetime.now().strftime('%d %B %Y, %H:%M WIB')} | "
            f"Total: {len(data)} data"
        )
        sub_cell.font = subtitle_font
        sub_cell.alignment = Alignment(horizontal="center", vertical="center")

        # Empty row
        start_row = 4

        # ===== HEADER ROW =====
        for col_idx, col_def in enumerate(self.COLUMNS, 1):
            cell = ws.cell(row=start_row, column=col_idx)
            cell.value = col_def["header"]
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = thin_border

        # ===== DATA ROWS =====
        for row_idx, item in enumerate(data, 1):
            row_num = start_row + row_idx
            fill = fill_odd if row_idx % 2 == 1 else fill_even

            for col_idx, col_def in enumerate(self.COLUMNS, 1):
                cell = ws.cell(row=row_num, column=col_idx)
                value = item.get(col_def["key"], "")
                cell.value = value
                cell.font = data_font
                cell.border = thin_border
                cell.fill = fill

                # Center alignment for specific columns
                if col_def["key"] in ("no", "rating", "total_review", "telepon"):
                    cell.alignment = center_alignment
                else:
                    cell.alignment = data_alignment

        # ===== SET COLUMN WIDTHS =====
        for col_idx, col_def in enumerate(self.COLUMNS, 1):
            col_letter = get_column_letter(col_idx)
            ws.column_dimensions[col_letter].width = col_def["width"]

        # ===== AUTO FILTER =====
        last_col_letter = get_column_letter(len(self.COLUMNS))
        last_row = start_row + len(data)
        ws.auto_filter.ref = f"A{start_row}:{last_col_letter}{last_row}"

        # ===== FREEZE PANES =====
        ws.freeze_panes = f"A{start_row + 1}"

        # ===== ROW HEIGHT =====
        ws.row_dimensions[1].height = 30
        ws.row_dimensions[2].height = 20

        # ===== SAVE =====
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_keyword = "".join(c if c.isalnum() else "_" for c in keyword)
        safe_city = "".join(c if c.isalnum() else "_" for c in city)
        filename = f"UMKM_{safe_keyword}_{safe_city}_{timestamp}.xlsx"
        filepath = os.path.join(self.output_dir, filename)

        wb.save(filepath)
        return filepath, filename
