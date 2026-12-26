export type DietType = "veg" | "jain" | "egg" | "nonveg";
export type VegType = "veg" | "egg" | "nonveg";
export type OrderStatus =
  | "confirmed"
  | "preparing"
  | "out_for_delivery"
  | "delivered"
  | "cancelled";

export interface UserProfile {
  id: string;
  email: string;
  name: string;
  city: string | null;
  diet: DietType | null;
  allergens: string[];
  budget: number | null;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: "bearer";
  user: UserProfile;
}

export interface Address {
  id: string;
  label: string;
  address_text: string;
  city: string;
  lat: number | null;
  lng: number | null;
  is_default: boolean;
  created_at: string;
}

export interface CreatedPersonalToken {
  id: string;
  label: string;
  token: string;
  expires_at: string | null;
  created_at: string;
}

export interface Restaurant {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string | null;
  lat: number | null;
  lng: number | null;
  rating: number | null;
  open_hours: string | null;
  is_open: boolean;
  price_band: number | null;
}

export interface Dish {
  id: string;
  restaurant_id: string;
  restaurant_name?: string | null;
  restaurant_city?: string | null;
  restaurant_is_open?: boolean | null;
  name: string;
  veg_type: VegType;
  jain_friendly: boolean;
  spice_level: number | null;
  allergen_info_known: boolean;
  allergens: string[] | null;
  price: number;
  prep_minutes: number | null;
  rating: number | null;
}

export interface CartItem {
  dish_id: string;
  dish_name: string;
  veg_type: VegType;
  jain_friendly: boolean;
  spice_level: number | null;
  unit_price: number;
  quantity: number;
  line_total: number;
  prep_minutes: number | null;
  allergen_info_known: boolean;
  allergens: string[] | null;
}

export interface CartCharges {
  subtotal: number;
  delivery_fee: number;
  tax: number;
  total_amount: number;
  free_delivery_threshold: number;
  tax_rate: number;
}

export interface Cart {
  cart_id: string;
  restaurant_id: string | null;
  restaurant_name: string | null;
  restaurant_is_open: boolean | null;
  items: CartItem[];
  item_count: number;
  charges: CartCharges;
  allergens_present: string[];
  has_unknown_allergens: boolean;
  updated_at: string;
}

export interface PrepareOrderResponse {
  confirmation_token: string;
  expires_at: string;
  restaurant_id: string;
  restaurant_name: string;
  item_count: number;
  items: CartItem[];
  charges: CartCharges;
  delivery_address_text: string | null;
  eta_minutes: number | null;
  eta_basis: string;
  allergen_warnings: string[];
  requires_high_value_confirm: boolean;
  high_value_threshold: number;
}

export interface OrderItem {
  dish_id: string;
  dish_name: string;
  unit_price: number;
  quantity: number;
  line_total: number;
  allergen_info_known: boolean;
  allergens: string[] | null;
}

export interface Order {
  id: string;
  restaurant_id: string;
  restaurant_name: string | null;
  status: OrderStatus;
  allowed_next_statuses: OrderStatus[];
  delivery_address_text: string | null;
  delivery_lat: number | null;
  delivery_lng: number | null;
  subtotal: number;
  delivery_fee: number;
  tax: number;
  total_amount: number;
  eta_minutes: number | null;
  eta_basis: string | null;
  items: OrderItem[];
  created_at: string;
  status_updated_at: string;
}

export interface ToolExecutionEvent {
  id: string;
  name: string;
  arguments: Record<string, unknown>;
  status: "running" | "success" | "error";
  result?: unknown;
  duration_ms?: number;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  tools?: ToolExecutionEvent[];
  restaurants?: Restaurant[];
  dishes?: Dish[];
  error?: string;
  streaming?: boolean;
}
