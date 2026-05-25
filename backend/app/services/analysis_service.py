from __future__ import annotations

from typing import Any

import pandas as pd
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models.entities import Alert, AnalysisResult, BomItem, InventoryItem, Order, SupplyItem


RISK_WEIGHT = {"low": 5, "medium": 15, "high": 30, "高": 30, "中": 15, "低": 5}


def _records(db: Session, model: type, dataset_id: int) -> list[dict[str, Any]]:
    rows = db.query(model).filter(model.dataset_id == dataset_id).all()
    return [{column.name: getattr(row, column.name) for column in model.__table__.columns} for row in rows]


def _risk_level(score: float) -> str:
    if score >= 70:
        return "high"
    if score >= 40:
        return "medium"
    return "low"


def run_analysis(db: Session, dataset_id: int) -> dict[str, Any]:
    orders = pd.DataFrame(_records(db, Order, dataset_id))
    bom = pd.DataFrame(_records(db, BomItem, dataset_id))
    inventory = pd.DataFrame(_records(db, InventoryItem, dataset_id))
    supply = pd.DataFrame(_records(db, SupplyItem, dataset_id))

    if orders.empty or bom.empty or inventory.empty:
        missing = []
        if orders.empty:
            missing.append("订单/整车产量数据，通常来自 car.xlsx")
        if bom.empty:
            missing.append("BOM 数据，通常来自 bom.xlsx")
        if inventory.empty:
            missing.append("库存数据，通常来自 pc.xlsx 或 rdc.xlsx")
        raise ValueError("分析数据不完整：缺少" + "、".join(missing))

    supply = supply if not supply.empty else pd.DataFrame(columns=["material_code", "incoming_qty", "incoming_date", "supplier", "risk_level"])
    supply["incoming_qty"] = pd.to_numeric(supply.get("incoming_qty", 0), errors="coerce").fillna(0)

    orders["order_qty"] = pd.to_numeric(orders["order_qty"], errors="coerce").fillna(0)
    orders["priority"] = pd.to_numeric(orders["priority"], errors="coerce").fillna(3).astype(int)
    bom["qty_per_product"] = pd.to_numeric(bom["qty_per_product"], errors="coerce").fillna(0)

    inventory_agg = (
        inventory.assign(available_qty=pd.to_numeric(inventory["available_qty"], errors="coerce").fillna(0))
        .groupby("material_code", as_index=False)
        .agg(available_qty=("available_qty", "sum"), safety_stock=("safety_stock", "max"), material_name=("material_name", "first"))
    )
    incoming_agg = supply.groupby("material_code", as_index=False).agg(incoming_qty=("incoming_qty", "sum")) if not supply.empty else pd.DataFrame(columns=["material_code", "incoming_qty"])
    stock = inventory_agg.merge(incoming_agg, on="material_code", how="left")
    stock["incoming_qty"] = stock["incoming_qty"].fillna(0)
    stock["available_qty"] = stock["available_qty"] + stock["incoming_qty"]

    demand = orders.merge(bom, on="product_code", how="inner", suffixes=("_order", ""))
    if demand.empty:
        raise ValueError("分析数据不完整：整车产量中的车型没有匹配到 BOM，请检查 car.xlsx 的整车号是否存在于 bom.xlsx")

    demand["required_qty"] = demand["order_qty"] * demand["qty_per_product"]
    demand = demand.merge(stock[["material_code", "available_qty"]], on="material_code", how="left")
    demand["available_qty"] = demand["available_qty"].fillna(0)

    total_required = demand.groupby("material_code", as_index=False).agg(total_required_qty=("required_qty", "sum"))
    demand = demand.merge(total_required, on="material_code", how="left")
    demand["shortage_qty"] = (demand["total_required_qty"] - demand["available_qty"]).clip(lower=0)
    demand["order_shortage_qty"] = (demand["required_qty"] - demand["available_qty"]).clip(lower=0)

    material_group = (
        demand.groupby(["material_code", "material_name"], as_index=False)
        .agg(required_qty=("required_qty", "sum"), available_qty=("available_qty", "max"), shortage_qty=("shortage_qty", "max"))
        .sort_values("shortage_qty", ascending=False)
    )

    supply_risk_by_material = {}
    if not supply.empty:
        for material_code, rows in supply.groupby("material_code"):
            levels = set(rows["risk_level"].astype(str).str.lower())
            supply_risk_by_material[material_code] = "high" if levels & {"high", "高"} else "medium" if levels & {"medium", "中"} else "low"

    shortage_results: list[dict[str, Any]] = []
    for _, row in material_group.iterrows():
        if float(row["shortage_qty"]) <= 0:
            continue
        supplier_risk = supply_risk_by_material.get(row["material_code"], "low")
        affected_orders = sorted(demand[(demand["material_code"] == row["material_code"]) & (demand["shortage_qty"] > 0)]["order_id"].unique().tolist())
        score = min(100, 35 + min(float(row["shortage_qty"]) / max(float(row["required_qty"]), 1) * 45, 45) + RISK_WEIGHT.get(supplier_risk, 5))
        shortage_results.append(
            {
                "material_code": row["material_code"],
                "material_name": row["material_name"],
                "required_qty": round(float(row["required_qty"]), 2),
                "available_qty": round(float(row["available_qty"]), 2),
                "shortage_qty": round(float(row["shortage_qty"]), 2),
                "affected_orders": affected_orders,
                "risk_score": round(score, 1),
                "risk_level": _risk_level(score),
                "risk_reason": f"需求 {row['required_qty']:.0f}，可用 {row['available_qty']:.0f}，缺口 {row['shortage_qty']:.0f}，影响 {len(affected_orders)} 个订单。",
            }
        )

    order_results: list[dict[str, Any]] = []
    for _, order in orders.iterrows():
        rows = demand[demand["order_id"] == order["order_id"]]
        missing = rows[rows["shortage_qty"] > 0]
        missing_materials = (
            missing[["material_code", "material_name", "shortage_qty"]]
            .drop_duplicates(subset=["material_code"])
            .head(20)
            .to_dict("records")
        )
        is_kitted = len(missing_materials) == 0
        order_score = min(100, len(missing_materials) * 8 + (10 if int(order["priority"]) <= 2 else 0))
        order_results.append(
            {
                "order_id": order["order_id"],
                "customer": order["customer"],
                "product_code": order["product_code"],
                "product_name": order["product_name"],
                "order_qty": float(order["order_qty"]),
                "due_date": str(order["due_date"]),
                "is_kitted": is_kitted,
                "missing_material_count": int(missing["material_code"].nunique()),
                "missing_materials": missing_materials,
                "risk_level": _risk_level(order_score),
            }
        )

    capacity_results: list[dict[str, Any]] = []
    for product_code, rows in demand.groupby("product_code"):
        product_name = str(rows["product_name"].iloc[0])
        order_qty = float(rows["order_qty"].iloc[0])
        support = rows[rows["qty_per_product"] > 0].assign(support_qty=lambda frame: frame["available_qty"] / frame["qty_per_product"])
        producible = float(max(0, support["support_qty"].min())) if not support.empty else 0
        capacity_results.append(
            {
                "product_code": product_code,
                "product_name": product_name,
                "order_qty": order_qty,
                "producible_qty": int(producible),
                "gap_qty": max(order_qty - int(producible), 0),
            }
        )

    supplier_risks = []
    if not supply.empty:
        for supplier, rows in supply.groupby("supplier"):
            high_materials = rows[rows["risk_level"].astype(str).str.lower().isin(["high", "高"])]["material_code"].nunique()
            supplier_risks.append(
                {
                    "supplier": supplier,
                    "material_count": int(rows["material_code"].nunique()),
                    "high_risk_material_count": int(high_materials),
                    "risk_level": "high" if high_materials else "medium" if rows["risk_level"].astype(str).str.lower().isin(["medium", "中"]).any() else "low",
                }
            )

    total_orders = len(order_results)
    kitted_orders = sum(1 for item in order_results if item["is_kitted"])
    high_risk_material_count = sum(1 for item in shortage_results if item["risk_level"] == "high")
    below_safety = _below_safety_items(inventory)
    summary = {
        "inventory_health_score": max(0, round(100 - len(shortage_results) * 6 - len(below_safety) * 3)),
        "kit_rate": round(kitted_orders / total_orders if total_orders else 0, 4),
        "delivery_fulfillment_rate": round(kitted_orders / total_orders if total_orders else 0, 4),
        "high_risk_material_count": high_risk_material_count,
        "shortage_material_count": len(shortage_results),
        "below_safety_stock_count": len(below_safety),
        "stagnant_inventory_amount": 0,
    }

    alerts = _build_alerts(dataset_id, shortage_results, below_safety, supplier_risks, order_results)
    result = {
        "dataset_id": dataset_id,
        "summary": summary,
        "shortages": shortage_results,
        "kit_analysis": order_results,
        "capacity_analysis": capacity_results,
        "supplier_risks": supplier_risks,
        "alerts": alerts,
    }

    db.execute(delete(AnalysisResult).where(AnalysisResult.dataset_id == dataset_id))
    db.execute(delete(Alert).where(Alert.dataset_id == dataset_id))
    db.add(AnalysisResult(dataset_id=dataset_id, result_json=result))
    for alert in alerts:
        db.add(Alert(dataset_id=dataset_id, **alert))
    db.commit()
    return result


def _below_safety_items(inventory: pd.DataFrame) -> list[dict[str, Any]]:
    rows = inventory[pd.to_numeric(inventory["available_qty"], errors="coerce") < pd.to_numeric(inventory["safety_stock"], errors="coerce")]
    return [
        {
            "material_code": row["material_code"],
            "material_name": row["material_name"],
            "available_qty": float(row["available_qty"]),
            "safety_stock": float(row["safety_stock"]),
        }
        for _, row in rows.iterrows()
    ]


def _build_alerts(dataset_id: int, shortages: list[dict[str, Any]], below_safety: list[dict[str, Any]], supplier_risks: list[dict[str, Any]], orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    for item in shortages[:20]:
        alerts.append(
            {
                "alert_type": "shortage",
                "risk_level": item["risk_level"],
                "target_type": "material",
                "target_code": item["material_code"],
                "title": f"{item['material_name']} 存在缺料风险",
                "reason": item["risk_reason"],
                "suggestion": "优先确认在途到货、替代料可用性，并同步受影响订单的交付计划。",
            }
        )
    for item in below_safety[:20]:
        alerts.append(
            {
                "alert_type": "safety_stock",
                "risk_level": "medium",
                "target_type": "material",
                "target_code": item["material_code"],
                "title": f"{item['material_name']} 低于安全库存",
                "reason": f"当前库存 {item['available_qty']:.0f}，安全库存 {item['safety_stock']:.0f}。",
                "suggestion": "建议复核安全库存策略，并评估补货或锁定库存。",
            }
        )
    for item in supplier_risks:
        if item["risk_level"] == "high":
            alerts.append(
                {
                    "alert_type": "supplier_risk",
                    "risk_level": "high",
                    "target_type": "supplier",
                    "target_code": item["supplier"],
                    "title": f"{item['supplier']} 存在高风险供应物料",
                    "reason": f"该供应商关联 {item['high_risk_material_count']} 个高风险物料。",
                    "suggestion": "建议采购优先跟进交期承诺和备选供应来源。",
                }
            )
    for item in orders:
        if not item["is_kitted"]:
            alerts.append(
                {
                    "alert_type": "delivery_risk",
                    "risk_level": item["risk_level"],
                    "target_type": "order",
                    "target_code": item["order_id"],
                    "title": f"订单 {item['order_id']} 存在交付风险",
                    "reason": f"缺失 {item['missing_material_count']} 个物料，当前无法齐套。",
                    "suggestion": "建议计划、采购、生产联合确认该订单是否需要调整优先级或交期。",
                }
            )
    return alerts


def run_substitution_simulation(db: Session, dataset_id: int, material_code: str, substitute_material_code: str, substitute_qty: float) -> dict[str, Any]:
    base = db.query(AnalysisResult).filter(AnalysisResult.dataset_id == dataset_id).first()
    if not base:
        raise ValueError("请先完成分析，再运行模拟")

    before = base.result_json
    inventory = db.query(InventoryItem).filter(
        InventoryItem.dataset_id == dataset_id,
        InventoryItem.material_code == material_code,
    ).first()
    if not inventory:
        raise ValueError("缺料物料不存在于库存表")

    inventory.available_qty += substitute_qty
    simulated = run_analysis(db, dataset_id)
    inventory = db.query(InventoryItem).filter(
        InventoryItem.dataset_id == dataset_id,
        InventoryItem.material_code == material_code,
    ).first()
    if inventory:
        inventory.available_qty -= substitute_qty
        run_analysis(db, dataset_id)

    return {
        "simulation_type": "substitution",
        "input_params": {
            "shortage_material_code": material_code,
            "substitute_material_code": substitute_material_code,
            "substitute_qty": substitute_qty,
        },
        "before": before["summary"],
        "after": simulated["summary"],
        "delta": {
            "kit_rate": round(simulated["summary"]["kit_rate"] - before["summary"]["kit_rate"], 4),
            "delivery_fulfillment_rate": round(simulated["summary"]["delivery_fulfillment_rate"] - before["summary"]["delivery_fulfillment_rate"], 4),
            "high_risk_material_count": simulated["summary"]["high_risk_material_count"] - before["summary"]["high_risk_material_count"],
            "shortage_material_count": simulated["summary"]["shortage_material_count"] - before["summary"]["shortage_material_count"],
        },
    }
