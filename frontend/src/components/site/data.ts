/** Every word on the public site. Keep it plain, and only claim what works today. */

export const BUSINESSES = [
  {
    id: "shops",
    name: "Online shops",
    line: "Orders and delivery",
    problem: "The customer paid, but the order never shipped.",
    help: "Exhibit finds which orders got stuck, which step failed and what caused it. You can put it right before customers write in.",
    steps: [
      { name: "Payment taken", state: "done" },
      { name: "Delivery booked", state: "failed" },
      { name: "Email sent", state: "waiting" },
    ],
    note: "stuck here!",
  },
  {
    id: "subscriptions",
    name: "Subscriptions",
    line: "Memberships and apps",
    problem: "The customer paid, but the account stays locked.",
    help: "Exhibit follows each sign-up from payment to open account. You see who is still waiting, not just that something is slow.",
    steps: [
      { name: "Payment taken", state: "done" },
      { name: "Account opened", state: "failed" },
      { name: "Welcome email", state: "waiting" },
    ],
    note: "paid, still locked out",
  },
  {
    id: "bookings",
    name: "Bookings",
    line: "Travel, events and clinics",
    problem: "The seat is held, but nobody knows if the payment worked.",
    help: "No answer is not the same as a failure. Exhibit marks the payment as unsure, so nobody charges the customer twice by mistake.",
    steps: [
      { name: "Seat held", state: "done" },
      { name: "Payment", state: "unsure" },
      { name: "Ticket sent", state: "waiting" },
    ],
    note: "check before you retry",
  },
  {
    id: "software",
    name: "Software teams",
    line: "Apps with many parts",
    problem: "An update went out, and now every page is slow.",
    help: "Exhibit lines up the slowdown with what changed just before it. You see the change to undo and the proof behind it.",
    steps: [
      { name: "Update released", state: "done" },
      { name: "Pages load", state: "failed" },
      { name: "Update undone", state: "waiting" },
    ],
    note: "it began right here",
  },
] as const;

export type StepState = "done" | "failed" | "unsure" | "waiting";
export const STEP_WORDS: Record<StepState, string> = {
  done: "Worked",
  failed: "Failed",
  unsure: "Not sure",
  waiting: "Waiting",
};

export const TEAMS = [
  { name: "Support", gets: "See which customers were affected, so you can tell them first." },
  { name: "Engineers", gets: "Get the likely cause with the proof attached, not a wall of logs." },
  { name: "Managers", gets: "Know how often things break and how long each fix took." },
];

export const STEPS = [
  {
    title: "Something breaks",
    text: "Your alert opens a case in Exhibit. It draws your app as a map and marks where the trouble shows.",
    image: "/site/services.webp",
    alt: "Exhibit’s service map. The website raised an alert and the product catalog is marked as the likely cause.",
  },
  {
    title: "Exhibit finds the cause",
    text: "The AI reads your records and suggests what went wrong. Every claim links to its proof, and weak guesses are marked as guesses.",
    image: "/site/incident.webp",
    alt: "A closed case in Exhibit. It names the checkout service as the cause and lists the proof.",
  },
  {
    title: "The fix is tried on a copy",
    text: "Before anything changes for customers, Exhibit runs the fix on a copy and shows you the result with and without it.",
    image: "/site/fix.webp",
    alt: "A trial in Exhibit. Failed requests drop from 100% without the fix to 1.1% with it.",
  },
  {
    title: "You see that it worked",
    text: "Exhibit keeps checking after the fix. The case closes only when the numbers stay healthy.",
    image: "/site/reports.webp",
    alt: "Exhibit’s reports page with two cases and the average time to a fix.",
  },
];

export const TOOLS = ["Prometheus", "Loki", "Jaeger", "Kubernetes", "Alertmanager", "OpenTelemetry", "Gemini", "OpenAI"];

export type PlanId = "basic" | "standard" | "enterprise";
export const PLANS: {
  id: PlanId;
  name: string;
  who: string;
  price: string;
  priceNote: string;
  points: string[];
  action: string;
}[] = [
  {
    id: "basic",
    name: "Basic",
    who: "For small teams who want to try it",
    price: "Free",
    priceNote: "during the pilot, no card needed",
    points: ["1 app, up to 3 people", "Finds causes and shows proof", "Map of your app", "Looks only, never changes anything"],
    action: "Start with Basic",
  },
  {
    id: "standard",
    name: "Standard",
    who: "For businesses with customers every day",
    price: "Ask us",
    priceNote: "we agree it with you during the pilot",
    points: ["Up to 5 apps and 20 people", "Everything in Basic", "Fixes that a person approves", "Follows orders, sign-ups or bookings", "Links problems with the same cause"],
    action: "Ask for Standard",
  },
  {
    id: "enterprise",
    name: "Enterprise",
    who: "For large companies with strict rules",
    price: "Custom",
    priceNote: "built around your needs",
    points: ["As many apps and people as you need", "Everything in Standard", "Help with setup and security review", "Company sign-in (planned)", "Run it on your own servers (planned)"],
    action: "Talk to us",
  },
];

export const QUESTIONS = [
  {
    q: "Can the AI change my app by itself?",
    a: "No. The AI can only read and suggest. Fixed rules decide what may run. In our practice shop, Exhibit can deploy a safe fix by itself when every check passes. On a real system, a person approves every fix.",
  },
  {
    q: "What if Exhibit isn’t sure?",
    a: "It says so. You see what it found, what is missing and what to check next. It never hides a guess as a fact.",
  },
  {
    q: "What do I need to get started?",
    a: "An app that already records its errors and speed with a tool such as Prometheus. Exhibit connects to it and only reads. If you just want a look, the practice shop runs on your own laptop.",
  },
  {
    q: "What happens to private information?",
    a: "Exhibit removes passwords, access keys and email addresses it recognises before anything goes to the AI. You choose which AI company to use.",
  },
  {
    q: "Do I have to pay now?",
    a: "No. Exhibit takes no payments during the pilot.",
  },
];

export const PEOPLE = ["Adarsh Kumar", "Arnav Paniya", "Adithya S P", "Deepak Kumar"];
