// Remotion's bundler turns an imported SVG into its address.
declare module "*.svg" {
  const address: string;
  export default address;
}
