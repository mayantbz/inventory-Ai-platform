from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models.entities import BomItem, InventoryItem, Order, SupplyItem


REQUIRED_SHEETS: dict[str, list[str]] = {
    "orders": ["order_id", "customer", "product_code", "product_name", "order_qty", "due_date", "priority"],
    "bom": ["product_code", "material_code", "material_name", "qty_per_product", "substitute_group"],
    "inventory": ["material_code", "material_name", "available_qty", "safety_stock", "warehouse"],
    "supply": ["material_code", "supplier", "incoming_qty", "incoming_date", "lead_time_days", "risk_level"],
}


def _optional_date(value: Any) -> Any:
    return None if pd.isna(value) or value == "" else value


def _norm(value: Any) -> str:
    return str(value).strip().lower().replace(" ", "").replace("_", "").replace("-", "")


def _pick(df: pd.DataFrame, aliases: list[str]) -> str | None:
    normalized = {_norm(column): column for column in df.columns}
    for alias in aliases:
        column = normalized.get(_norm(alias))
        if column is not None:
            return column
    return None


def _num(series: pd.Series | int | float, default: float = 0) -> pd.Series:
    if isinstance(series, pd.Series):
        return pd.to_numeric(series, errors="coerce").fillna(default)
    return pd.Series(dtype="float64")


def _text(series: pd.Series | str, default: str = "") -> pd.Series:
    if isinstance(series, pd.Series):
        return series.fillna(default).astype(str).str.strip()
    return pd.Series(dtype="object")


def validate_workbook(path: Path) -> dict[str, Any]:
    workbook = pd.ExcelFile(path)
    found = set(workbook.sheet_names)
    validation: dict[str, Any] = {"ok": True, "sheets": {}, "errors": []}

    for sheet, required_columns in REQUIRED_SHEETS.items():
        if sheet not in found:
            validation["ok"] = False
            validation["errors"].append(f"缺少 Sheet：{sheet}")
            validation["sheets"][sheet] = {"exists": False, "missing_columns": required_columns}
            continue
        df = pd.read_excel(path, sheet_name=sheet)
        columns = [str(column).strip() for column in df.columns]
        missing = [column for column in required_columns if column not in columns]
        validation["sheets"][sheet] = {
            "exists": True,
            "rows": int(len(df)),
            "missing_columns": missing,
        }
        if missing:
            validation["ok"] = False
            validation["errors"].append(f"{sheet} 缺少字段：{', '.join(missing)}")

    return validation


def import_workbook(db: Session, dataset_id: int, path: Path) -> None:
    validation = validate_workbook(path)
    if not validation["ok"]:
        raise ValueError("; ".join(validation["errors"]))

    for model in [Order, BomItem, InventoryItem, SupplyItem]:
        db.execute(delete(model).where(model.dataset_id == dataset_id))

    orders = pd.read_excel(path, sheet_name="orders")
    bom = pd.read_excel(path, sheet_name="bom")
    inventory = pd.read_excel(path, sheet_name="inventory")
    supply = pd.read_excel(path, sheet_name="supply")

    orders["due_date"] = pd.to_datetime(orders["due_date"], errors="coerce").dt.date
    supply["incoming_date"] = pd.to_datetime(supply["incoming_date"], errors="coerce").dt.date

    for _, row in orders.fillna("").iterrows():
        db.add(
            Order(
                dataset_id=dataset_id,
                order_id=str(row["order_id"]),
                customer=str(row["customer"]),
                product_code=str(row["product_code"]),
                product_name=str(row["product_name"]),
                order_qty=float(row["order_qty"] or 0),
                due_date=_optional_date(row["due_date"]),
                priority=int(row["priority"] or 3),
            )
        )

    for _, row in bom.fillna("").iterrows():
        db.add(
            BomItem(
                dataset_id=dataset_id,
                product_code=str(row["product_code"]),
                material_code=str(row["material_code"]),
                material_name=str(row["material_name"]),
                qty_per_product=float(row["qty_per_product"] or 0),
                substitute_group=str(row["substitute_group"] or "") or None,
            )
        )

    for _, row in inventory.fillna("").iterrows():
        db.add(
            InventoryItem(
                dataset_id=dataset_id,
                material_code=str(row["material_code"]),
                material_name=str(row["material_name"]),
                available_qty=float(row["available_qty"] or 0),
                safety_stock=float(row["safety_stock"] or 0),
                warehouse=str(row["warehouse"] or "default"),
            )
        )

    for _, row in supply.fillna("").iterrows():
        db.add(
            SupplyItem(
                dataset_id=dataset_id,
                material_code=str(row["material_code"]),
                supplier=str(row["supplier"]),
                incoming_qty=float(row["incoming_qty"] or 0),
                incoming_date=_optional_date(row["incoming_date"]),
                lead_time_days=int(row["lead_time_days"] or 0),
                risk_level=str(row["risk_level"] or "low").lower(),
            )
        )

    db.commit()


def inspect_workbooks(paths: list[Path]) -> dict[str, Any]:
    detected: list[dict[str, Any]] = []
    for path in paths:
        workbook = pd.ExcelFile(path)
        for sheet in workbook.sheet_names:
            df = pd.read_excel(path, sheet_name=sheet, nrows=5)
            kind = classify_sheet(sheet, list(df.columns))
            detected.append(
                {
                    "file": path.name,
                    "sheet": sheet,
                    "kind": kind,
                    "columns": [str(column) for column in df.columns],
                }
            )

    kinds = {item["kind"] for item in detected}
    missing = []
    if "orders" not in kinds:
        missing.append("订单/产量计划")
    if "bom" not in kinds:
        missing.append("BOM")
    if "inventory" not in kinds:
        missing.append("库存")
    return {"ok": not missing, "detected": detected, "missing": missing}


def classify_sheet(sheet_name: str, columns: list[Any]) -> str:
    cols = {_norm(column) for column in columns}
    sheet = _norm(sheet_name)
    if {"orderid", "productcode", "orderqty"}.issubset(cols):
        return "orders"
    if {"productcode", "materialcode", "qtyperproduct"}.issubset(cols):
        return "bom"
    if {"materialcode", "availableqty"}.issubset(cols):
        return "inventory"
    if {"materialcode", "incomingqty"}.issubset(cols):
        return "supply"
    if "整车号" in cols and ("产量" in cols or "计划量" in cols):
        return "orders"
    if "整车号" in cols and ("组件号" in cols or "零件号" in cols):
        return "bom"
    if ("物料" in cols and "非限制使用的库存" in cols) or ("零件" in cols and "可用数量" in cols):
        return "inventory"
    if "供应" in sheet or "supply" in sheet:
        return "supply"
    return "unknown"


def import_flexible_workbooks(db: Session, dataset_id: int, paths: list[Path]) -> dict[str, Any]:
    inspection = inspect_workbooks(paths)
    if not inspection["ok"]:
        raise ValueError("缺少必要数据：" + "、".join(inspection["missing"]))

    for model in [Order, BomItem, InventoryItem, SupplyItem]:
        db.execute(delete(model).where(model.dataset_id == dataset_id))

    frames = _load_detected_frames(paths)
    orders = _map_orders(frames["orders"], frames["bom"])
    bom = _map_bom(frames["bom"])
    planned_products = set(orders["product_code"].astype(str))
    bom = bom[bom["product_code"].astype(str).isin(planned_products)].copy()
    if bom.empty:
        raise ValueError("整车产量数据中的车型没有匹配到 BOM，请检查 car.xlsx 的整车号是否存在于 bom.xlsx")
    inventory = _map_inventory(frames["inventory"], bom)
    supply = _map_supply(frames["inventory"], frames["supply"])

    _insert_orders(db, dataset_id, orders)
    _insert_bom(db, dataset_id, bom)
    _insert_inventory(db, dataset_id, inventory)
    _insert_supply(db, dataset_id, supply)
    db.commit()
    return inspection


def _load_detected_frames(paths: list[Path]) -> dict[str, list[pd.DataFrame]]:
    frames: dict[str, list[pd.DataFrame]] = {"orders": [], "bom": [], "inventory": [], "supply": []}
    for path in paths:
        workbook = pd.ExcelFile(path)
        for sheet in workbook.sheet_names:
            df = pd.read_excel(path, sheet_name=sheet)
            df.columns = [str(column).strip() for column in df.columns]
            kind = classify_sheet(sheet, list(df.columns))
            if kind in frames:
                frames[kind].append(df)
    return frames


def _map_orders(order_frames: list[pd.DataFrame], bom_frames: list[pd.DataFrame]) -> pd.DataFrame:
    product_names: dict[str, str] = {}
    for df in bom_frames:
        product_col = _pick(df, ["product_code", "整车号", "车型", "车型编码"])
        name_col = _pick(df, ["product_name", "物料描述", "整车描述", "车型名称"])
        if product_col and name_col:
            names = df[[product_col, name_col]].dropna().drop_duplicates(subset=[product_col])
            product_names.update(dict(zip(_text(names[product_col]), _text(names[name_col]))))

    rows: list[pd.DataFrame] = []
    for df in order_frames:
        order_col = _pick(df, ["order_id", "订单编号", "订单号"])
        product_col = _pick(df, ["product_code", "整车号", "车型", "车型编码"])
        product_name_col = _pick(df, ["product_name", "车型名称", "物料描述"])
        qty_col = _pick(df, ["order_qty", "产量", "计划量", "需求数量", "数量"])
        customer_col = _pick(df, ["customer", "客户", "客户名称"])
        due_col = _pick(df, ["due_date", "交付日期", "需求日期", "计划日期"])
        priority_col = _pick(df, ["priority", "优先级"])
        if not product_col or not qty_col:
            continue
        products = _text(df[product_col])
        mapped = pd.DataFrame(
            {
                "order_id": _text(df[order_col]) if order_col else products.map(lambda code: f"PLAN-{code}"),
                "customer": _text(df[customer_col], "未指定客户") if customer_col else "未指定客户",
                "product_code": products,
                "product_name": _text(df[product_name_col]) if product_name_col else products.map(lambda code: product_names.get(code, code)),
                "order_qty": _num(df[qty_col]),
                "due_date": pd.to_datetime(df[due_col], errors="coerce").dt.date if due_col else None,
                "priority": _num(df[priority_col], 3).astype(int) if priority_col else 3,
            }
        )
        rows.append(mapped)
    if not rows:
        raise ValueError("未识别到订单或整车产量计划")
    return pd.concat(rows, ignore_index=True)


def _map_bom(bom_frames: list[pd.DataFrame]) -> pd.DataFrame:
    rows: list[pd.DataFrame] = []
    for df in bom_frames:
        product_col = _pick(df, ["product_code", "整车号", "车型", "车型编码"])
        material_col = _pick(df, ["material_code", "组件号", "零件号", "物料"])
        material_name_col = _pick(df, ["material_name", "对象描述", "零件名称", "物料描述"])
        qty_col = _pick(df, ["qty_per_product", "组件数量(CUn)", "组件数量", "数量", "用量"])
        substitute_col = _pick(df, ["substitute_group", "替代料组", "可选的BOM"])
        safety_col = _pick(df, ["safety_stock", "安全库存"])
        if not product_col or not material_col or not qty_col:
            continue
        mapped = pd.DataFrame(
            {
                "product_code": _text(df[product_col]),
                "material_code": _text(df[material_col]),
                "material_name": _text(df[material_name_col]) if material_name_col else _text(df[material_col]),
                "qty_per_product": _num(df[qty_col]),
                "substitute_group": _text(df[substitute_col]) if substitute_col else "",
                "safety_stock": _num(df[safety_col]) if safety_col else 0,
            }
        )
        rows.append(mapped)
    if not rows:
        raise ValueError("未识别到 BOM 数据")
    return pd.concat(rows, ignore_index=True)


def _map_inventory(inventory_frames: list[pd.DataFrame], bom: pd.DataFrame) -> pd.DataFrame:
    safety = bom.groupby("material_code", as_index=False)["safety_stock"].max()
    rows: list[pd.DataFrame] = []
    for df in inventory_frames:
        material_col = _pick(df, ["material_code", "物料", "零件", "零件号"])
        material_name_col = _pick(df, ["material_name", "物料描述", "零件名称"])
        qty_col = _pick(df, ["available_qty", "非限制使用的库存", "可用数量", "库存数量"])
        warehouse_col = _pick(df, ["warehouse", "仓库名称", "仓库", "存储地点", "库位名称", "库位"])
        if not material_col or not qty_col:
            continue
        mapped = pd.DataFrame(
            {
                "material_code": _text(df[material_col]),
                "material_name": _text(df[material_name_col]) if material_name_col else _text(df[material_col]),
                "available_qty": _num(df[qty_col]),
                "warehouse": _text(df[warehouse_col], "default") if warehouse_col else "default",
            }
        )
        rows.append(mapped)
    if not rows:
        raise ValueError("未识别到库存数据")
    inventory = pd.concat(rows, ignore_index=True)
    inventory = (
        inventory.groupby(["material_code", "material_name"], as_index=False)
        .agg(available_qty=("available_qty", "sum"), warehouse=("warehouse", lambda values: ",".join(sorted(set(str(v) for v in values if str(v))))))
        .merge(safety, on="material_code", how="left")
    )
    inventory["safety_stock"] = inventory["safety_stock"].fillna(0)
    return inventory


def _map_supply(inventory_frames: list[pd.DataFrame], supply_frames: list[pd.DataFrame]) -> pd.DataFrame:
    rows: list[pd.DataFrame] = []
    for df in supply_frames:
        material_col = _pick(df, ["material_code", "物料", "零件"])
        supplier_col = _pick(df, ["supplier", "供应商名称", "供应商"])
        qty_col = _pick(df, ["incoming_qty", "在途数量", "待入库数量"])
        date_col = _pick(df, ["incoming_date", "到货日期", "预计到货日期"])
        risk_col = _pick(df, ["risk_level", "风险等级"])
        if material_col and supplier_col:
            rows.append(
                pd.DataFrame(
                    {
                        "material_code": _text(df[material_col]),
                        "supplier": _text(df[supplier_col]),
                        "incoming_qty": _num(df[qty_col]) if qty_col else 0,
                        "incoming_date": pd.to_datetime(df[date_col], errors="coerce").dt.date if date_col else None,
                        "lead_time_days": 0,
                        "risk_level": _text(df[risk_col], "low") if risk_col else "low",
                    }
                )
            )
    for df in inventory_frames:
        material_col = _pick(df, ["material_code", "物料", "零件"])
        supplier_col = _pick(df, ["supplier", "供应商名称", "供应商"])
        if material_col and supplier_col:
            rows.append(
                pd.DataFrame(
                    {
                        "material_code": _text(df[material_col]),
                        "supplier": _text(df[supplier_col]).replace("", "未知供应商"),
                        "incoming_qty": 0,
                        "incoming_date": None,
                        "lead_time_days": 0,
                        "risk_level": "low",
                    }
                )
            )
    if not rows:
        return pd.DataFrame(columns=["material_code", "supplier", "incoming_qty", "incoming_date", "lead_time_days", "risk_level"])
    supply = pd.concat(rows, ignore_index=True)
    supply = supply[supply["supplier"].astype(str).str.strip().ne("")]
    return supply.drop_duplicates(subset=["material_code", "supplier"])


def _insert_orders(db: Session, dataset_id: int, orders: pd.DataFrame) -> None:
    for _, row in orders.fillna("").iterrows():
        db.add(
            Order(
                dataset_id=dataset_id,
                order_id=str(row["order_id"]),
                customer=str(row["customer"] or "未指定客户"),
                product_code=str(row["product_code"]),
                product_name=str(row["product_name"] or row["product_code"]),
                order_qty=float(row["order_qty"] or 0),
                due_date=_optional_date(row["due_date"]),
                priority=int(row["priority"] or 3),
            )
        )


def _insert_bom(db: Session, dataset_id: int, bom: pd.DataFrame) -> None:
    for _, row in bom.fillna("").iterrows():
        db.add(
            BomItem(
                dataset_id=dataset_id,
                product_code=str(row["product_code"]),
                material_code=str(row["material_code"]),
                material_name=str(row["material_name"]),
                qty_per_product=float(row["qty_per_product"] or 0),
                substitute_group=str(row["substitute_group"] or "") or None,
            )
        )


def _insert_inventory(db: Session, dataset_id: int, inventory: pd.DataFrame) -> None:
    for _, row in inventory.fillna("").iterrows():
        db.add(
            InventoryItem(
                dataset_id=dataset_id,
                material_code=str(row["material_code"]),
                material_name=str(row["material_name"]),
                available_qty=float(row["available_qty"] or 0),
                safety_stock=float(row["safety_stock"] or 0),
                warehouse=str(row["warehouse"] or "default"),
            )
        )


def _insert_supply(db: Session, dataset_id: int, supply: pd.DataFrame) -> None:
    for _, row in supply.fillna("").iterrows():
        db.add(
            SupplyItem(
                dataset_id=dataset_id,
                material_code=str(row["material_code"]),
                supplier=str(row["supplier"] or "未知供应商"),
                incoming_qty=float(row["incoming_qty"] or 0),
                incoming_date=_optional_date(row["incoming_date"]),
                lead_time_days=int(row["lead_time_days"] or 0),
                risk_level=str(row["risk_level"] or "low").lower(),
            )
        )
