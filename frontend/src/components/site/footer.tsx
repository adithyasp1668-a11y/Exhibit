import Link from "next/link";
import { BUSINESSES } from "./data";
import { Eye } from "./site";

const COLUMNS = [
  {
    title: "Exhibit",
    links: [
      ["/#how", "How it works"],
      ["/#safety", "Safety"],
      ["/#plans", "Plans"],
      ["/#questions", "Questions"],
    ],
  },
  { title: "Who it’s for", links: BUSINESSES.map((item) => [`/#${item.id}`, item.name]) },
  {
    title: "Your account",
    links: [
      ["/login", "Log in"],
      ["/signup", "Sign up"],
      ["/overview", "Open the dashboard"],
    ],
  },
];

export function Footer() {
  return (
    <footer className="foot">
      <div className="wrap foot-top">
        <p className="foot-line">Every answer comes with its proof.</p>
        {COLUMNS.map(({ title, links }) => (
          <nav key={title} aria-label={title}>
            <h2>{title}</h2>
            {links.map(([href, label]) => (
              <Link key={href} href={href}>
                {label}
              </Link>
            ))}
          </nav>
        ))}
      </div>
      <div className="foot-word" aria-hidden="true">
        <span>e</span>
        <Eye className="foot-eye" />
        <span>hibit</span>
      </div>
    </footer>
  );
}
