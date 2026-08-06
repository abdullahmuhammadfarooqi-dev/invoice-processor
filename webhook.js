const express = require('express');
const crypto = require('crypto');
const app = express();

app.use(express.json());

const sleep = (ms) => new Promise(resolve => setTimeout(resolve, ms));

async function fetchWithRetry(url, options, maxAttempts = 3) {
    const delays = [1000, 2000, 4000];

    for (let i = 0; i < maxAttempts; i++) {
        try {
            const response = await fetch(url, options);
            if (!response.ok) {
                // 4xx errors are permanent, do not retry (unless 429)
                if (response.status >= 400 && response.status < 500 && response.status !== 429) {
                    throw new Error(`Permanent HTTP Error: ${response.status}`);
                }
                throw new Error(`Server HTTP Error: ${response.status}`);
            }
            return response;
        } catch (error) {
            console.log(`[Webhook] Attempt ${i + 1} failed: ${error.message}`);
            if (i === maxAttempts - 1 || error.message.includes('Permanent')) {
                throw error;
            }
            console.log(`[Webhook] Retrying in ${delays[i] / 1000} seconds...`);
            await sleep(delays[i]);
        }
    }
}

app.post('/webhook/invoices', async (req, res) => {
    let idempotencyKey = req.headers['idempotency-key'];

    // Hash payload if key is missing to ensure idempotency is content-based, not random
    if (!idempotencyKey) {
        const hash = crypto.createHash('sha256');
        hash.update(JSON.stringify(req.body));
        idempotencyKey = hash.digest('hex');
    }

    const { vendor, line_items, total } = req.body;
    if (!vendor || !line_items || total === undefined) {
        return res.status(400).json({ error: "Missing required invoice fields" });
    }

    console.log(`[Webhook] Received invoice for ${vendor} (Key: ${idempotencyKey})`);

    // Acknowledge receipt quickly to the external caller
    res.status(200).json({ status: "received" });

    // Forward to FastAPI Agent with Retry Logic
    try {
        await fetchWithRetry('http://127.0.0.1:8000/api/process-invoice', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(req.body)
        });
        console.log(`[Webhook] Successfully forwarded to FastAPI Agent.`);
    } catch (error) {
        console.error(`[Webhook] Forwarding permanently failed: ${error.message}`);
    }
});

app.listen(3000, () => console.log('Express webhook receiver listening on port 3000'));