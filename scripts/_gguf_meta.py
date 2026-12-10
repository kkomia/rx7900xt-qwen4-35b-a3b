import struct, sys

PATH = r'D:/models/Qwen4-35B-A3B/gsq-iq3xxs/gsq-trunk40.gguf'
f = open(PATH, 'rb')

def rd(fmt):
    n = struct.calcsize(fmt)
    return struct.unpack(fmt, f.read(n))[0]

def rstr():
    n = rd('<Q')
    return f.read(n).decode('utf-8', 'replace')

magic = f.read(4)
version = rd('<I')
n_tensors = rd('<Q')
n_kv = rd('<Q')
print('magic', magic, 'version', version, 'tensors', n_tensors, 'kv', n_kv)

SCALAR = {0: ('<B', 'u8'), 1: ('<b', 'i8'), 2: ('<H', 'u16'), 3: ('<h', 'i16'),
          4: ('<I', 'u32'), 5: ('<i', 'i32'), 6: ('<f', 'f32'), 7: ('<?', 'bool'),
          10: ('<Q', 'u64'), 11: ('<q', 'i64'), 12: ('<d', 'f64')}

def read_value(t):
    if t in SCALAR:
        return rd(SCALAR[t][0])
    if t == 8:
        return rstr()
    if t == 9:
        et = rd('<I')
        n = rd('<Q')
        if et in SCALAR:
            sz = struct.calcsize(SCALAR[et][0])
            f.seek(sz * n, 1)
            return '<array of %d x %s>' % (n, SCALAR[et][1])
        if et == 8:
            for _ in range(n):
                rstr()
            return '<array of %d strings>' % n
        return '<array type %d>' % et
    raise ValueError('bad type %d' % t)

KEYS = ('context', 'rope', 'yarn', 'n_ctx', 'max_position', 'block_count', 'expert', 'head', 'embd')
for _ in range(n_kv):
    k = rstr()
    t = rd('<I')
    v = read_value(t)
    low = k.lower()
    if any(s in low for s in KEYS):
        print('%-46s = %s' % (k, v))
