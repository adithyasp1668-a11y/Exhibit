import Image from "next/image";

export default function ExhibitBrand({ compact = false }) {
  const size = compact ? 24 : 32;
  return (
    <span className={`exhibit-brand${compact ? " exhibit-brand-compact" : ""}`}>
      <Image src="/exhibit.svg" alt="" width={size} height={size} unoptimized />
      Exhibit
    </span>
  );
}
