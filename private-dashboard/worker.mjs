import dashboardHtml from "./dashboard-template.mjs";
const host="dashboard.ainvestmentbank.ai";
const headers={
  "Cache-Control":"no-store",
  "Content-Type":"text/html; charset=utf-8",
  "X-Content-Type-Options":"nosniff",
  "Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src https://api.github.com https://raw.githubusercontent.com https://www.ainvestmentbank.ai https://ainvestmentbank.ai; frame-ancestors 'none'; base-uri 'none'",
  "Referrer-Policy":"no-referrer"
};
export default {async fetch(request) {
  const url=new URL(request.url);
  if(url.hostname!==host||url.protocol!=="https:")return new Response("Not found",{status:404,headers});
  if(request.method!=="GET")return new Response("Method not allowed",{status:405,headers});
  if(url.pathname!=="/")return new Response("Not found",{status:404,headers});
  return new Response(dashboardHtml,{status:200,headers});
}};
