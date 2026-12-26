// App con IA (sembrado): la salida del modelo va a eval y a innerHTML
const OpenAI = require('openai');
const client = new OpenAI();

async function resolver(pregunta) {
  const r = await client.chat.completions.create({ model: 'gpt-4o', messages: [{ role: 'user', content: pregunta }] });
  const codigo = r.choices[0].message.content;
  return eval(codigo);                                                       // llm-sumidero
}

module.exports = { resolver };
