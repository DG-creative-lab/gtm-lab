// Shared by the local storefront and its isolated Chromium evaluation.
// A visited link never becomes the shopper's saved preference.
export function resolveBlend(variants, search, saved, policy, mechanism) {
  const matches = new URLSearchParams(search).getAll("variant");
  const requested = variants.find((v) => v.id === matches[0]);
  const preference = variants.find((v) => v.name === saved);
  const house = variants.find((v) => v.name === "House");
  const fallback = preference ?? house;
  if (matches.length && (matches.length !== 1 || !requested))
    return [null, null, null];

  // Server rendering cannot read browser storage. Hydration can.
  const legacy = mechanism === "aligned" ? (requested ?? house) : house;
  const first = policy.render && requested ? requested : legacy;
  const intended = requested ?? fallback;
  if (policy.startup) return [first, intended, intended];

  // Unpatched startup behaviours from the prior diagnosis.
  if (mechanism === "initial") return [first, first, first];
  if (mechanism === "reset") return [first, intended, first];
  if (mechanism === "preference")
    return [first, preference ?? intended, preference ?? intended];
  if (mechanism === "late") return [first, first, intended];
  if (mechanism === "link" || mechanism === "aligned")
    return [first, intended, intended];
  throw Error("Unknown storefront behaviour");
}

export function displayBlend(variant) {
  return {
    name: variant?.name ?? "Check link",
    sku: variant?.sku ?? null,
    id: variant?.id ?? null,
    buy: variant?.available ? "/buy/" + variant.id + ":1" : null,
  };
}
