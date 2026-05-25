export type Summary = {
  inventory_health_score: number;
  kit_rate: number;
  delivery_fulfillment_rate: number;
  high_risk_material_count: number;
  shortage_material_count: number;
  below_safety_stock_count: number;
  stagnant_inventory_amount: number;
};

export type Shortage = {
  material_code: string;
  material_name: string;
  required_qty: number;
  available_qty: number;
  shortage_qty: number;
  affected_orders: string[];
  risk_score: number;
  risk_level: string;
  risk_reason: string;
};

export type KitOrder = {
  order_id: string;
  customer: string;
  product_code: string;
  product_name: string;
  order_qty: number;
  due_date: string;
  is_kitted: boolean;
  missing_material_count: number;
  risk_level: string;
};

export type CapacityItem = {
  product_code: string;
  product_name: string;
  order_qty: number;
  producible_qty: number;
  gap_qty: number;
};

export type SupplierRisk = {
  supplier: string;
  material_count: number;
  high_risk_material_count: number;
  risk_level: string;
};

export type AlertItem = {
  alert_id?: number;
  alert_type: string;
  risk_level: string;
  target_type: string;
  target_code: string;
  title: string;
  reason: string;
  suggestion: string;
  created_at?: string;
};

export type AnalysisResult = {
  dataset_id: number;
  summary: Summary;
  shortages: Shortage[];
  kit_analysis: KitOrder[];
  capacity_analysis: CapacityItem[];
  supplier_risks: SupplierRisk[];
  alerts: AlertItem[];
};

