import { expect, request as requestFactory, test } from '@playwright/test';
import { loginViaAPI } from '../../helpers/auth';
import { PERSONAS } from '../../helpers/personas';

test.beforeEach(({ baseURL }) => {
  const url = new URL(baseURL || 'http://invalid');
  if (!['localhost', '127.0.0.1'].includes(url.hostname) || url.port !== '8002') {
    throw new Error('Website route concurrency checks require the isolated local regression site.');
  }
});

test('parallel employee page loads all render the portal without route-cache errors', async ({ request }) => {
  await loginViaAPI(request, PERSONAS.employee.email, PERSONAS.employee.password);
  const routes = ['home', 'todos', 'profile', 'expense-claim', 'advances', 'work-logs', 'records'];
  const tokens = await Promise.all(Array.from({ length: 18 }, async (_, index) => {
    const route = `/volunteering/${routes[index % routes.length]}`;
    const response = await request.get(route);
    expect(response.status(), route).toBe(200);
    const html = await response.text();
    expect(html, route).toContain('id="app"');
    expect(new URL(response.url()).pathname, route).toBe(route);
    const token = html.match(/window\.csrf_token\s*=\s*"([^"]+)"/)?.[1];
    expect(token, route).toBeTruthy();
    return token!;
  }));
  expect(new Set(tokens).size, 'Every page in one session must use the same token').toBe(1);
  const method = '/api/method/volunteering.volunteering.home_service.get_home_payload';
  expect((await request.post(method, { headers: { 'X-Frappe-CSRF-Token': tokens[0] }, data: {} })).status()).toBe(200);
  expect((await request.post(method, { headers: { 'X-Frappe-CSRF-Token': 'incorrect-token' }, data: {} })).status()).toBe(400);
});

test('parallel guest visits retain login protection without route-cache errors', async ({ request }) => {
  await Promise.all(Array.from({ length: 12 }, async (_, index) => {
    const route = ['/volunteering/home', '/volunteering/work-logs', '/volunteering/records'][index % 3];
    const response = await request.get(route);
    expect(response.status(), route).toBe(200);
    expect(new URL(response.url()).pathname, route).toBe('/volunteering/login');
    expect(await response.text(), route).toContain('id="login_email"');
  }));
});

test('native bootstrap retains independent CSRF tokens for two sessions of the same employee', async ({ baseURL }) => {
  const first = await requestFactory.newContext({ baseURL });
  const second = await requestFactory.newContext({ baseURL });
  try {
    const clients = [first, second];
    const tokens = await Promise.all(clients.map(async client => {
      await loginViaAPI(client, PERSONAS.employee.email, PERSONAS.employee.password);
      const response = await client.get('/api/method/volunteering.volunteering.mobile_session.get_mobile_session');
      expect(response.status()).toBe(200);
      const data = (await response.json()).message;
      expect(data.user).toBe(PERSONAS.employee.email);
      expect(data.csrf_token).toBeTruthy();
      return data.csrf_token as string;
    }));
    expect(tokens[0]).not.toBe(tokens[1]);
    const method = '/api/method/volunteering.volunteering.home_service.get_home_payload';
    expect((await first.post(method, { headers: { 'X-Frappe-CSRF-Token': tokens[0] }, data: {} })).status()).toBe(200);
    expect((await second.post(method, { headers: { 'X-Frappe-CSRF-Token': tokens[0] }, data: {} })).status()).toBe(400);
  } finally {
    await Promise.all([first.dispose(), second.dispose()]);
  }
});
