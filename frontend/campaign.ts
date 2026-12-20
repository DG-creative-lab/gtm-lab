export type Profile = {
  label: string;
  aliases: string[];
  expected: "Fits" | "No fit" | "Unclear" | "Ask";
};
export type Campaign = {
  library?: import("./plugins/ai_visibility/Knowledge").Pin;
  replication?: { factor?: "occasion" };
  brief: Record<string, string>;
  profiles: Record<string, Profile>;
  default_case: string;
  review_hint: string;
  documents: { title: string; text: string }[];
  current: { text: string } | null;
  offers: unknown[];
  plan: Record<string, unknown>;
  sources: unknown[];
};
export function downloadCampaign(campaign: Campaign) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(campaign, null, 2)], { type: "application/json" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = "campaign.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
