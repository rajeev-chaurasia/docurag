import react from "@vitejs/plugin-react";
import { type Connect, defineConfig } from "vite";
import { POST } from "./api/ask";

/** Runs the function that Vercel runs, for the page on this computer. */
const ask: Connect.NextHandleFunction = async (request, response) => {
  if (request.method !== "POST") return void response.writeHead(405).end();
  let body = "";
  for await (const part of request.setEncoding("utf8")) body += part;
  const headers = { "content-type": request.headers["content-type"] ?? "" };
  const url = "http://localhost/api/ask";
  const reply = await POST(new Request(url, { method: "POST", headers, body }));
  response.writeHead(reply.status, Object.fromEntries(reply.headers));
  response.end(await reply.text());
};

export default defineConfig({
  plugins: [
    react(),
    {
      name: "ask",
      configureServer: (server) => void server.middlewares.use("/api/ask", ask),
      configurePreviewServer: (server) => void server.middlewares.use("/api/ask", ask),
    },
  ],
});
