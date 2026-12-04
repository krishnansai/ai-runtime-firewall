import { defineConfig, devices } from '@playwright/test';
export default defineConfig({
  testDir:'./tests', fullyParallel:false, workers:1, retries:0,
  reporter:[['list']], use:{baseURL:'http://127.0.0.1:4175',trace:'retain-on-failure'},
  projects:[{name:'chromium',use:{...devices['Desktop Chrome']}}],
  webServer:[
    {command:'../.venv/bin/python ../scripts/e2e_server.py',url:'http://127.0.0.1:8011/api/health',reuseExistingServer:false},
    {command:'API_TARGET=http://127.0.0.1:8011 npm run dev -- --port 4175 --strictPort',url:'http://127.0.0.1:4175',reuseExistingServer:false}
  ]
});
