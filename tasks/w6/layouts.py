"""Native department attributes supplement the shared data warehouse lineage."""

from .books import code


def view(name, day):
    if name in (
        "Treasury opening",
        "Progress clearing",
        "Credit allocations",
        "Bank routing",
        "Treasury holdbacks",
        "Project cash clearing",
    ):
        return "cash"
    if day in (7, 11) or name in ("Illinois purchases", "Supplier tax ledger"):
        return "tax"
    if day in (4, 10) or name == "Quality quarantine":
        return "plant"
    if day in (5, 6) or name == "Financial products sales":
        return "channel"
    if day in (8, 12):
        return "report"
    return "procurement"


COLUMNS = {
    "cash": [
        "subledger",
        "journal_type",
        "cash_pool",
        "clearing_channel",
        "bank_batch",
        "remittance_locator",
        "reconciliation_account",
        "business_date",
        "value_date",
        "cashflow_category",
        "settlement_method",
        "ledger_owner",
    ],
    "tax": [
        "tax_year",
        "filing_unit",
        "tax_book",
        "return_currency",
        "sourcing_state",
        "tax_department",
        "state_registration",
        "supporting_schedule",
        "deduction_method",
        "source_owner",
        "reversal_review",
        "document_series",
    ],
    "plant": [
        "work_package",
        "inspection_station",
        "equipment_class",
        "serial_range_start",
        "inspection_lot",
        "commissioning_team",
        "cost_center",
        "maintenance_district",
        "service_voltage",
        "inspection_plan",
        "calibration_record",
        "attachment_register",
    ],
    "channel": [
        "dealer_territory",
        "dealer_agreement",
        "selling_division",
        "revenue_stream",
        "sales_channel",
        "return_location",
        "settlement_cycle",
        "product_family",
        "customer_class",
        "delivery_region",
        "warranty_program",
        "clearing_book",
    ],
    "report": [
        "reporting_unit",
        "operating_segment",
        "comparative_period",
        "consolidation_book",
        "elimination_counterparty",
        "release_cycle",
        "disclosure_currency",
        "rounding_level",
        "period_type",
        "ledger_basis",
        "ownership_scope",
        "consolidation_package",
    ],
    "procurement": [
        "buyer_group",
        "requisition_id",
        "replenishment_mode",
        "container_class",
        "incoterm",
        "unloading_zone",
        "warehouse_bin",
        "shipping_lane",
        "transport_mode",
        "inspection_class",
        "warranty_term",
        "source_agreement",
    ],
}


def attributes(domain, i, j):
    reference = code(domain, i * 10 + j)
    if domain == "cash":
        return [
            "AP-US",
            "cash application",
            "USD operating",
            "bank file",
            reference,
            "ACH-" + reference,
            "Bank clearing – trade",
            f"2024-12-{10 + j}",
            f"2024-12-{11 + j}",
            "Capital purchases",
            "domestic ACH",
            "US treasury",
        ]
    if domain == "tax":
        return [
            2024,
            "US domestic combined",
            "Federal regular",
            "USD",
            "IL",
            "US corporate tax",
            "IL-FAC-" + str(i % 8 + 1),
            "Industrial additions",
            "Accrual",
            "US controller",
            "Quarterly",
            "TX-" + reference,
        ]
    if domain == "plant":
        return [
            code("work package", i),
            "Bay " + str(j + 1),
            "Capital tooling",
            reference,
            "INSP-" + code("shipment", 10 * i + j),
            ("Commissioning West", "Commissioning East")[i % 2],
            "CC-" + str(4100 + i % 57),
            "District " + str(i % 9 + 1),
            "480V",
            "PQ-24-R2",
            "CAL-" + str(114 + j),
            "ENG-" + code("engineer", i),
        ]
    if domain == "channel":
        return [
            ("Great Lakes", "Central Plains", "Ohio Valley")[i % 3],
            code("dealer", i),
            "Industrial Systems",
            "External / dealer services",
            "Franchised distribution",
            "Depot " + str(j % 4 + 1),
            "Quarterly",
            "Industrial components",
            "Authorized reseller",
            "Central US",
            "Equipment assurance",
            "Distributor clearing",
        ]
    if domain == "report":
        return [
            code("division", i),
            "Industrial operations",
            "FY2023",
            "US consolidation",
            "IC-" + str(i % 11),
            "Annual close",
            "USD",
            "unrounded",
            "Fiscal year",
            "US GAAP",
            "Wholly owned",
            "CONS-" + reference,
        ]
    return [
        "Heavy components",
        "REQ-" + code("po", i),
        "Project order",
        "Returnable steel",
        ("DAP", "FCA")[i % 2],
        "Zone " + str(i % 7 + 1),
        "BIN-" + str(i % 11 + 1),
        "MW-" + str(j % 4 + 1),
        "Road",
        "Dimensional",
        "24 months",
        "MSA-" + code("agreement", i),
    ]
