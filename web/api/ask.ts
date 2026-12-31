import { createHash } from "node:crypto";
import { fromTemporaryCredentials } from "@aws-sdk/credential-providers";
import { awsCredentialsProvider } from "@vercel/oidc-aws-credentials-provider";
import { AwsClient } from "aws4fetch";

/**
 * Pass a visitor's question to the service, signed as a reader of the agency it is about.
 *
 * The browser never holds a key. The service applies the same rules it applies to everyone,
 * and tells visitors apart by the session name made here.
 */

const AGENCIES = ["dmv", "ssa", "studentaid", "va"];
const LONGEST = 500;

export async function POST(request: Request) {
  // A page on another site cannot send this type without the browser asking first.
  if (request.headers.get("content-type") !== "application/json") return refuse(415, "send JSON");
  const { agency, question } = (await request.json().catch(() => null)) ?? {};
  if (!AGENCIES.includes(agency) || typeof question !== "string" || question.length > LONGEST) {
    return refuse(400, "bad request");
  }
  try {
    const { API_URL, SERVICE_REGION } = process.env;
    const keys = await reader(agency, visitor(request))();
    const service = new AwsClient({
      ...keys,
      service: "execute-api",
      region: SERVICE_REGION,
      retries: 0,
    });
    const reply = await service.fetch(`${API_URL}/${agency}/answers`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ question }),
    });
    if (reply.ok) return Response.json(await reply.json());
    if (reply.status === 429) {
      const headers = { "retry-after": reply.headers.get("retry-after") ?? "60" };
      return Response.json({ error: "too many questions" }, { status: 429, headers });
    }
    // Other errors can name the role and the account, so they are not passed on.
    console.error(reply.status);
  } catch (error) {
    // The question is never logged, here or in the service.
    console.error((error as Error).name);
  }
  return refuse(503, "temporarily unavailable, try again");
}

const refuse = (status: number, error: string) => Response.json({ error }, { status });

/** The same name all day for one address, without keeping the address. */
function visitor(request: Request) {
  const address = request.headers.get("x-real-ip") ?? "this computer";
  const day = new Date().toISOString().slice(0, 10);
  return `web-${createHash("sha256").update(`${day} ${address}`).digest("hex").slice(0, 24)}`;
}

function reader(agency: string, session: string) {
  const role = `arn:aws:iam::${process.env.ACCOUNT}:role/docurag-${agency}-reader`;
  if (process.env.VERCEL) {
    return awsCredentialsProvider({ roleArn: role, roleSessionName: session });
  }
  return fromTemporaryCredentials({
    params: { RoleArn: role, RoleSessionName: session },
    clientConfig: { region: process.env.SERVICE_REGION },
  });
}
