import { notFound } from "next/navigation";
import Loading from "../loading";

export default function PreloaderPreview() {
  if (process.env.NODE_ENV !== "development") notFound();
  return <Loading />;
}
