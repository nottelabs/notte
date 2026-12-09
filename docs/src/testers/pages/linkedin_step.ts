import { NotteClient } from 'notte-sdk';

const client = new NotteClient({
  apiKey: process.env.NOTTE_API_KEY,
});

await client.Session().use(async (page) => {
  const url = 'https://www.linkedin.com/';

  // Observe the page and pick the next action from the ones it offers
  await page.execute({ type: 'goto', url });
  const observation = await page.observe();
  const jobs = observation.space.interaction_actions.find(
    (action) => action.type === 'click' && /jobs/i.test(action.text_label ?? action.description ?? ''),
  );
  if (jobs) {
    const result = await page.execute({ type: 'click', id: jobs.id });
    console.log(result.message);
  }
});
