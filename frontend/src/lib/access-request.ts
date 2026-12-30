export type AccessRequest = { name: string; email: string; company: string; business: string; plan: string };
export type RequestProblems = Partial<Record<keyof AccessRequest, string>>;

export function requestProblems({ name, email, company }: AccessRequest): RequestProblems {
  const problems: RequestProblems = {};
  if (!name.trim()) problems.name = "Enter your name.";
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) problems.email = "Enter an email address like you@company.com.";
  if (!company.trim()) problems.company = "Enter your company’s name.";
  return problems;
}

export function requestText({ name, email, company, business, plan }: AccessRequest) {
  return [
    "Please open an Exhibit account for:",
    `Name: ${name.trim()}`,
    `Email: ${email.trim()}`,
    `Company: ${company.trim()}`,
    `Business: ${business}`,
    `Plan: ${plan}`,
  ].join("\n");
}
