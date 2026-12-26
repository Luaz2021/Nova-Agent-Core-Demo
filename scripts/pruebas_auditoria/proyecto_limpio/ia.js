// App con IA (limpia): la salida del modelo es texto y se pinta como texto
const OpenAI = require('openai');
const client = new OpenAI();

async function resolver(pregunta, nodo) {
  const r = await client.chat.completions.create({ model: 'gpt-4o', messages: [{ role: 'user', content: pregunta }] });
  nodo.textContent = r.choices[0].message.content;
}

module.exports = { resolver };
