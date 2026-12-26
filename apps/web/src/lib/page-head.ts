/** The meta block most routes share; `robots: noindex` keeps app pages out of search results. */
export function pageHead({
  title,
  description,
  type = "website",
  noindex = false,
}: {
  title: string;
  description: string;
  type?: "website" | "article";
  noindex?: boolean;
}) {
  return {
    meta: [
      { title },
      { name: "description", content: description },
      { property: "og:title", content: title },
      { property: "og:description", content: description },
      { property: "og:type", content: type },
      { name: "twitter:card", content: "summary_large_image" },
      ...(noindex ? [{ name: "robots", content: "noindex" }] : []),
    ],
  };
}
