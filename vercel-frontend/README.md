# Vercel frontend

Vercel serves public/static; other requests are proxied to the Render Flask app, which renders dynamic HTML.
When Render static assets change, sync them into public/static and redeploy this branch.
