import { createHash } from 'node:crypto';
import { appendFileSync, readFileSync } from 'node:fs';
import { createConnection } from 'node:net';
import { isDeepStrictEqual } from 'node:util';

export const name = 'longworkmem-tools';
export const inject = ['tools', 'llm', 'systemPrompt', 'attachments'];
const byName = (left, right) => left.name.localeCompare(right.name);

async function dispatch(path, request, signal, timeoutMs = 150_000) {
  const socket = createConnection({ path, allowHalfOpen: true, signal });
  socket.setTimeout(timeoutMs, () => socket.destroy(new Error('Benchmark tool timed out')));
  socket.setEncoding('utf8');
  try {
    socket.write(JSON.stringify(request) + '\n');
    let reply = '';
    for await (const chunk of socket) reply += chunk;
    const { error, result } = JSON.parse(reply);
    if (error) throw new Error(error);
    return result;
  } finally {
    socket.destroy();
  }
}

export function apply(ctx, config) {
  const schemas = config.specs.map(({ name, description, inputSchema }) => ({
    name, description, parameters: inputSchema,
  })).sort(byName);
  let imageCapable = false;
  async function requireImageInput(signal) {
    if (imageCapable) return;
    const info = await ctx.llm.resolveModelInfo(config.provider, config.model, signal);
    if (!info.inputModalities?.includes('image')) {
      throw new Error(`Model ${config.model} must declare image input for this benchmark task`);
    }
    imageCapable = true;
  }

  ctx.on('agent/created', ({ agent }) => {
    if (agent.session.id !== config.sessionId) return;
    // The benchmark already gives the model the path to its Docker workspace.
    agent.ctx.systemPrompt.context({
      name: 'working-directory:current',
      order: agent.ctx.systemPrompt.getContextOrder('WORKING_DIRECTORY'),
      required: false,
      text: () => '',
    });
    for (const schema of schemas) {
      agent.ctx.tools.register({
        ...schema,
        output: {
          schema: { type: 'object' },
          render: (_args, value) => [value.block],
          presentationMeta: (_args, value) => value.meta ?? null,
        },
        async execute(args, exec) {
          const value = await dispatch(config.socket, {
            sessionId: agent.session.id, callId: exec.callId, name: schema.name, args,
            shift: Number(readFileSync(config.shiftFile, 'utf8')),
          }, exec.signal, config.toolTimeoutMs);
          if (value?.type === 'image' && typeof value.data === 'string') {
            await requireImageInput(exec.signal);
            const data = Buffer.from(value.data, 'base64');
            const attachment = await ctx.attachments.saveImage({ data, mediaType: value.mimeType });
            return { block: { type: 'image', attachment },
                     meta: { sourceSha256: createHash('sha256').update(data).digest('hex') } };
          }
          return { block: { type: 'text', text: typeof value === 'string' ? value : JSON.stringify(value) } };
        },
      });
    }
  });

  ctx.on('llm/stream', async function* (options, next) {
    const { sessionId, provider, model, purpose, maxTokens, reasoningEffort } = options;
    const row = {
      sessionId, provider, model, purpose: purpose ?? 'decision',
      shift: Number(readFileSync(config.shiftFile, 'utf8')),
      maxTokens: maxTokens ?? null, reasoningEffort: reasoningEffort ?? null,
      responseModel: null, usage: null, finish: null,
    };
    const start = Date.now();
    try {
      if (sessionId !== config.sessionId || provider !== config.provider || model !== config.model
          || (!purpose && !isDeepStrictEqual([...(options.tools ?? [])].sort(byName), schemas))) {
        throw new Error('Unexpected benchmark model route or tool schema');
      }
      if (config.requiresImages) await requireImageInput(options.signal);
      for await (const chunk of next()) {
        if (chunk.type === 'usage' && Object.values(chunk.usage).some(value => value > 0)) {
          row.usage = chunk.usage;
        }
        if (chunk.type === 'finish') row.finish = chunk.reason.kind;
        row.responseModel = chunk.replayState?.response?.responseModel ?? row.responseModel;
        yield chunk;
      }
    } finally {
      row.elapsedMs = Date.now() - start;
      appendFileSync(config.requests, JSON.stringify(row) + '\n', { mode: 0o600 });
    }
  });
}
