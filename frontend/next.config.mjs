/** @type {import("next").NextConfig} */
const nextConfig = {
  // S3 + CloudFront 정적 배포 (docs/dev-environment.md)
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
};

export default nextConfig;
