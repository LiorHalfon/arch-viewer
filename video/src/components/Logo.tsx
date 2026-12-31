import { Img } from "remotion";
import logo from "../../../docs/images/logo-light.svg";

// The README's own logo, tower and name, at the size of its drawing (5475 by 920).
export const Logo = ({ width }: { width: number }) => <Img src={logo} style={{ width, height: (width * 920) / 5475 }} />;
