from pathlib import Path

import pandas as pd


def main() -> None:
    output = Path(__file__).resolve().parents[1] / "uploads" / "sample_inventory_mvp.xlsx"
    output.parent.mkdir(parents=True, exist_ok=True)

    orders = pd.DataFrame(
        [
            ["O-1001", "客户A", "CAR-A", "车型A", 120, "2026-06-10", 1],
            ["O-1002", "客户B", "CAR-B", "车型B", 80, "2026-06-15", 2],
            ["O-1003", "客户A", "CAR-C", "车型C", 60, "2026-06-20", 3],
        ],
        columns=["order_id", "customer", "product_code", "product_name", "order_qty", "due_date", "priority"],
    )
    bom = pd.DataFrame(
        [
            ["CAR-A", "M-1001", "电池模组", 1, "BAT"],
            ["CAR-A", "M-1002", "控制器", 2, ""],
            ["CAR-A", "M-1003", "线束", 4, ""],
            ["CAR-B", "M-1001", "电池模组", 1, "BAT"],
            ["CAR-B", "M-1004", "座椅总成", 1, ""],
            ["CAR-C", "M-1005", "驱动电机", 1, ""],
            ["CAR-C", "M-1002", "控制器", 1, ""],
        ],
        columns=["product_code", "material_code", "material_name", "qty_per_product", "substitute_group"],
    )
    inventory = pd.DataFrame(
        [
            ["M-1001", "电池模组", 150, 80, "WH-01"],
            ["M-1002", "控制器", 210, 120, "WH-01"],
            ["M-1003", "线束", 390, 180, "WH-02"],
            ["M-1004", "座椅总成", 45, 60, "WH-02"],
            ["M-1005", "驱动电机", 30, 40, "WH-01"],
            ["M-2001", "替代电池模组", 90, 20, "WH-03"],
        ],
        columns=["material_code", "material_name", "available_qty", "safety_stock", "warehouse"],
    )
    supply = pd.DataFrame(
        [
            ["M-1001", "供应商甲", 20, "2026-06-08", 14, "high"],
            ["M-1002", "供应商乙", 50, "2026-06-12", 7, "medium"],
            ["M-1004", "供应商丙", 20, "2026-06-18", 10, "high"],
            ["M-1005", "供应商丁", 15, "2026-06-25", 21, "medium"],
        ],
        columns=["material_code", "supplier", "incoming_qty", "incoming_date", "lead_time_days", "risk_level"],
    )

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        orders.to_excel(writer, sheet_name="orders", index=False)
        bom.to_excel(writer, sheet_name="bom", index=False)
        inventory.to_excel(writer, sheet_name="inventory", index=False)
        supply.to_excel(writer, sheet_name="supply", index=False)

    print(output)


if __name__ == "__main__":
    main()

