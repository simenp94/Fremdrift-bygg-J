// Kjøres av Netlify ved hver publisering: lager site/config.js fra miljøvariablene
// SUPABASE_URL og SUPABASE_ANON_KEY (settes i Netlify, ikke i repoet).
const fs = require('fs');
const url = process.env.SUPABASE_URL, key = process.env.SUPABASE_ANON_KEY;
if (!url || !key) { console.error('Mangler SUPABASE_URL eller SUPABASE_ANON_KEY i Netlify (Site configuration → Environment variables).'); process.exit(1); }
fs.writeFileSync(__dirname + '/../site/config.js', 'window.FREMDRIFT_CONFIG=' + JSON.stringify({ supabaseUrl: url, supabaseAnonKey: key }) + ';\n');
console.log('config.js laget for', url);
