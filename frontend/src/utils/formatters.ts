/**
 * Number and currency scaling formatter supporting:
 * - Full exact notation (with commas)
 * - Auto Compact (K, M, B)
 * - Indian numbering system: Thousands (K), Lakhs (L), Crores (Cr)
 * - Dedicated Thousands (K), Lakhs (L), Crores (Cr), Millions (M)
 */

export type NumberScaleMode =
  | "full"
  | "auto"
  | "indian"
  | "thousands"
  | "lakhs"
  | "crores"
  | "millions";

export interface FormatScaleOptions {
  prefix?: string;
  suffix?: string;
  precision?: number;
  isPercentage?: boolean;
}

/**
 * Trims unnecessary trailing decimal zeros (e.g. 33.40 -> 33.4, 33.00 -> 33).
 */
function cleanDecimals(num: number, maxDecimals: number = 2): string {
  const fixed = num.toFixed(maxDecimals);
  return fixed.replace(/\.?0+$/, "");
}

/**
 * Parses numeric raw value from a display string if raw_value is not explicitly available.
 */
export function extractRawNumber(displayStr: string | number | undefined | null): number {
  if (typeof displayStr === "number") return displayStr;
  if (!displayStr) return 0;
  const cleaned = String(displayStr).replace(/[$,\s%A-Za-z]/g, "");
  const parsed = parseFloat(cleaned);
  return isNaN(parsed) ? 0 : parsed;
}

/**
 * Detects if a KPI or metric is a percentage based on units and display string.
 */
export function isPercentageMetric(units?: string, displayStr?: string): boolean {
  if (units === "percentage" || units === "%") return true;
  if (displayStr && String(displayStr).trim().endsWith("%")) return true;
  return false;
}

/**
 * Detects if a metric is a currency based on units and display string.
 */
export function detectCurrencyPrefix(units?: string, displayStr?: string): string {
  if (units === "currency" || units === "$") return "$";
  if (units === "₹" || units === "inr") return "₹";
  if (units === "€") return "€";
  if (units === "£") return "£";
  if (displayStr) {
    const s = String(displayStr).trim();
    if (s.startsWith("$")) return "$";
    if (s.startsWith("₹")) return "₹";
    if (s.startsWith("€")) return "€";
    if (s.startsWith("£")) return "£";
  }
  return "";
}

/**
 * Detects custom unit suffix (e.g., "Employees", "Units", "Orders") if not generic.
 */
export function detectUnitSuffix(units?: string): string {
  if (!units) return "";
  const u = units.trim().toLowerCase();
  if (["currency", "$", "percentage", "%", "count", "number", "pending"].includes(u)) {
    return "";
  }
  return ` ${units.trim()}`;
}

/**
 * Primary formatting function to format numbers based on selected scale mode.
 */
export function formatValueWithScale(
  val: number | undefined | null,
  scale: NumberScaleMode = "full",
  options?: FormatScaleOptions
): string {
  if (val === undefined || val === null || isNaN(val)) {
    return "0";
  }

  const prefix = options?.prefix || "";
  const suffix = options?.suffix || "";

  // Percentages should not be scaled into thousands/lakhs/crores
  if (options?.isPercentage) {
    const prec = options.precision !== undefined ? options.precision : 1;
    return `${prefix}${val.toFixed(prec)}%`;
  }

  const absVal = Math.abs(val);
  const sign = val < 0 ? "-" : "";

  switch (scale) {
    case "full": {
      const prec = options?.precision ?? (Number.isInteger(val) ? 0 : 2);
      return `${sign}${prefix}${absVal.toLocaleString(undefined, {
        minimumFractionDigits: prec,
        maximumFractionDigits: prec,
      })}${suffix}`;
    }

    case "thousands": {
      const scaled = absVal / 1000;
      return `${sign}${prefix}${scaled.toLocaleString(undefined, {
        minimumFractionDigits: 0,
        maximumFractionDigits: 1,
      })} K${suffix}`;
    }

    case "lakhs": {
      // 1 Lakh = 100,000 (10^5)
      const scaled = absVal / 100000;
      return `${sign}${prefix}${cleanDecimals(scaled, 2)} L${suffix}`;
    }

    case "crores": {
      // 1 Crore = 10,000,000 (10^7)
      const scaled = absVal / 10000000;
      return `${sign}${prefix}${cleanDecimals(scaled, 2)} Cr${suffix}`;
    }

    case "millions": {
      // 1 Million = 1,000,000 (10^6)
      const scaled = absVal / 1000000;
      return `${sign}${prefix}${cleanDecimals(scaled, 2)} M${suffix}`;
    }

    case "indian": {
      // Smart Indian notation:
      // >= 1 Crore (10,000,000) -> Cr
      // >= 1 Lakh (100,000) -> L
      // >= 1 Thousand (1,000) -> K
      // < 1,000 -> full exact number
      if (absVal >= 10000000) {
        const cr = absVal / 10000000;
        return `${sign}${prefix}${cleanDecimals(cr, 2)} Cr${suffix}`;
      } else if (absVal >= 100000) {
        const l = absVal / 100000;
        return `${sign}${prefix}${cleanDecimals(l, 2)} L${suffix}`;
      } else if (absVal >= 1000) {
        const k = absVal / 1000;
        return `${sign}${prefix}${cleanDecimals(k, 1)} K${suffix}`;
      } else {
        const prec = options?.precision ?? (Number.isInteger(val) ? 0 : 2);
        return `${sign}${prefix}${absVal.toLocaleString(undefined, {
          maximumFractionDigits: prec,
        })}${suffix}`;
      }
    }

    case "auto":
    default: {
      // Smart International notation:
      // >= 1 Billion (10^9) -> B
      // >= 1 Million (10^6) -> M
      // >= 1 Thousand (10^3) -> K
      // < 1,000 -> full exact number
      if (absVal >= 1000000000) {
        return `${sign}${prefix}${cleanDecimals(absVal / 1e9, 2)}B${suffix}`;
      } else if (absVal >= 1000000) {
        return `${sign}${prefix}${cleanDecimals(absVal / 1e6, 2)}M${suffix}`;
      } else if (absVal >= 1000) {
        return `${sign}${prefix}${cleanDecimals(absVal / 1e3, 1)}K${suffix}`;
      } else {
        const prec = options?.precision ?? (Number.isInteger(val) ? 0 : 2);
        return `${sign}${prefix}${absVal.toLocaleString(undefined, {
          maximumFractionDigits: prec,
        })}${suffix}`;
      }
    }
  }
}
