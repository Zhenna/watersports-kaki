// Deploy-time settings. The API address depends on where the page is served from.
const host = globalThis.location?.hostname;
const onThisMachine = host === "localhost" || host === "127.0.0.1";

export const CONFIG = {
  API_BASE: onThisMachine ? "http://127.0.0.1:8000" : "https://api.watersportskaki.sg",
  // Sign-in (Phase 2). Both values are public by design: they're in every Supabase app's page. The project URL and the
  // publishable ("anon") key come from Supabase, Settings > API keys. Never put the service_role / secret key here.
  SUPABASE_URL: "https://isdtrzsvytxppprcxbeq.supabase.co",
  SUPABASE_KEY: "sb_publishable_hbZXuQg8mJ2xcIHlO1zLYw_qK8Onnrh",
  // "preview": account screens show on localhost, or in a browser that opened the app once with ?accounts=1
  // (?accounts=0 turns that off). "on": for everyone. The backend's WSK_ACCOUNTS and pilot list are the real gate.
  ACCOUNTS: "preview",
  // Where "I'm interested" leads until in-app rooms exist.
  INTEREST_URL: "https://forms.gle/a8mwPQpaSkaex2w37",
  // The form behind the "Never tried" card. The page fills in the sport, the place and the time the visitor picks.
  // Each entry number belongs to one question in the form. See docs/INTEREST_FORM.md.
  LEARNER_FORM: {
    url: "https://docs.google.com/forms/d/e/1FAIpQLSd1ec2MIiWsiZHpd0LbylRj48aB1gGdJahSAXWNE82ykpnQQw/viewform",
    sport: { param: "entry.1617939969" },
    place: { param: "entry.1273714450" },
    when: {
      param: "entry.482057281",
      values: { weekend: "Weekend", weekday: "Weekday", flexible: "Flexible" },
    },
  },
};