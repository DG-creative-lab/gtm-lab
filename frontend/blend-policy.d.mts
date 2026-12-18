export type Blend = {
  name: string;
  id: string;
  sku: string;
  available: boolean;
};
export type Policy = { render: boolean; startup: boolean };
export function resolveBlend(
  variants: Blend[],
  search: string,
  saved: string | null,
  policy: Policy,
  mechanism: string,
): (Blend | null)[];
export function displayBlend(variant: Blend | null): {
  name: string;
  sku: string | null;
  id: string | null;
  buy: string | null;
};
