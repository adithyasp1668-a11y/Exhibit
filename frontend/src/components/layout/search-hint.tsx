const examples = [
  "report a problem",
  "find a cause",
  "review fixes",
  "service map",
];

export function SearchHint() {
  return (
    <span className="search-hint" aria-hidden="true">
      Search
      <span className="search-examples">
        {examples.map((example, index) => (
          <span
            key={example}
            style={{
              animationDelay: `${index * 4}s`,
              width: `${example.length}ch`,
            }}
          >
            {example}
          </span>
        ))}
      </span>
    </span>
  );
}
