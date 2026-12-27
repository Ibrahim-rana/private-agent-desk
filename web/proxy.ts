import { timingSafeEqual, createHash } from "node:crypto";
import { NextResponse, type NextRequest } from "next/server";

const hash = (s: string) => createHash("sha256").update(s).digest();

/** Every page needs a name and the desk password. */
export function proxy(req: NextRequest) {
  const expected = process.env.DESK_PASSWORD ?? "";
  const given = Buffer.from(req.headers.get("authorization")?.replace(/^Basic /, "") ?? "", "base64").toString("utf8");
  const at = given.indexOf(":");
  if (expected.length >= 8 && at > 0 && timingSafeEqual(hash(given.slice(at + 1)), hash(expected))) return NextResponse.next();
  return new NextResponse("Sign in with your name and the desk password", {
    status: 401, headers: { "WWW-Authenticate": 'Basic realm="Agent desk", charset="UTF-8"' },
  });
}
