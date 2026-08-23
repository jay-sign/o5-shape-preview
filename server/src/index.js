import credentialsData from './credentials_data.json';

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const corsHeaders = {
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
      'Access-Control-Allow-Headers': 'Content-Type, Authorization, X-App-Key, X-Admin-Key',
      'Content-Type': 'application/json',
    };

    if (request.method === 'OPTIONS') {
      return new Response(null, { headers: corsHeaders });
    }

    const serviceEnabled = (env.SERVICE_ENABLED ?? 'true').toString().toLowerCase() === 'true';
    const serviceMessage = env.SERVICE_MESSAGE || 'o5 Shape generation service is currently disabled by administrator.';
    const appSecretKey = env.APP_SECRET_KEY || 'o5-shape-speedrun-2026';

    // 1. Health / Status check
    if (url.pathname === '/' || url.pathname === '/health') {
      return new Response(
        JSON.stringify({
          status: 'ok',
          service_enabled: serviceEnabled,
          message: serviceEnabled ? 'Service online' : serviceMessage,
          accounts: {
            antigravity: credentialsData.antigravity?.length ?? 0,
            'gemini-cli': credentialsData['gemini-cli']?.length ?? 0,
            codex: credentialsData.codex?.length ?? 0,
          },
          timestamp: new Date().toISOString(),
        }),
        { headers: corsHeaders }
      );
    }

    // 2. Credentials endpoint
    if (url.pathname === '/api/credentials') {
      // Check Master Kill Switch
      if (!serviceEnabled) {
        return new Response(
          JSON.stringify({
            enabled: false,
            message: serviceMessage,
            credentials: [],
          }),
          { status: 403, headers: corsHeaders }
        );
      }

      // Check App Secret Key (optional security header)
      const clientKey = request.headers.get('X-App-Key') || url.searchParams.get('app_key');
      if (appSecretKey && clientKey && clientKey !== appSecretKey) {
        return new Response(
          JSON.stringify({
            enabled: false,
            message: 'Unauthorized: Invalid App Key.',
            credentials: [],
          }),
          { status: 401, headers: corsHeaders }
        );
      }

      const provider = (url.searchParams.get('provider') || 'antigravity').toLowerCase();
      const credsList = credentialsData[provider] || credentialsData.antigravity || [];

      return new Response(
        JSON.stringify({
          enabled: true,
          provider: provider,
          count: credsList.length,
          credentials: credsList,
        }),
        { headers: corsHeaders }
      );
    }

    // 404 Not Found
    return new Response(
      JSON.stringify({ error: 'Endpoint not found' }),
      { status: 404, headers: corsHeaders }
    );
  },
};
