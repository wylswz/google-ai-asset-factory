"""Make a copy of a single GLB clip for controller-driven locomotion."""
import argparse
import json
import math
from pathlib import Path
import struct


def convert(source, target, joint, axis):
    data = bytearray(source.read_bytes())
    magic, version, size, length, kind = struct.unpack_from('<4sIII4s', data)
    if (magic, version, size, kind) != (b'glTF', 2, len(data), b'JSON'):
        raise ValueError('Expected GLB 2.0')
    doc = json.loads(data[20:20+length])
    binary_size, tag = struct.unpack_from('<I4s', data, 20+length)
    start = 28+length
    if tag != b'BIN\0' or start+binary_size != size or doc.get('meshes'):
        raise ValueError('Expected an embedded animation-only GLB')
    animation, = doc['animations']
    channel, = [c for c in animation['channels'] if c['target']['path'] == 'translation'
                and doc['nodes'][c['target']['node']]['name'] == joint]
    sampler = animation['samplers'][channel['sampler']]
    output = sampler['output']
    accessor = doc['accessors'][output]
    view = doc['bufferViews'][accessor['bufferView']]
    if (sampler.get('interpolation', 'LINEAR') not in ('LINEAR', 'STEP')
            or accessor['componentType'] != 5126 or accessor['type'] != 'VEC3'
            or 'sparse' in accessor or view['buffer'] != 0
            or sum(s['output'] == output for s in animation['samplers']) != 1
            or sum(c['sampler'] == channel['sampler'] for c in animation['channels']) != 1):
        raise ValueError('Expected a dedicated dense float VEC3 translation track')
    # Append an independent track: other accessors may alias the original bytes.
    blob = data[start:]
    offset = len(blob)
    values = []
    for i in range(accessor['count']):
        pos = accessor.get('byteOffset', 0) + i * view.get('byteStride', 12)
        if pos < 0 or pos+12 > view['byteLength']:
            raise ValueError('Invalid translation offset')
        xyz = list(struct.unpack_from('<3f', data, start+view.get('byteOffset', 0)+pos))
        if not all(map(math.isfinite, xyz)):
            raise ValueError('Non-finite translation')
        values.append(xyz[axis])
        xyz[axis] = values[0]
        blob.extend(struct.pack('<3f', *xyz))
    accessor.update(bufferView=len(doc['bufferViews']), byteOffset=0)
    doc['bufferViews'].append(dict(buffer=0, byteOffset=offset, byteLength=len(blob)-offset))
    doc['buffers'][0]['byteLength'] = len(blob)
    for key in ('min', 'max'):
        if key in accessor:
            accessor[key][axis] = values[0]
    header = json.dumps(doc, separators=(',', ':')).encode()
    header += b' ' * (-len(header) % 4)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(struct.pack('<4sIII4s', magic, version, 28+len(header)+len(blob),
                                   len(header), kind) + header + struct.pack('<I4s', len(blob), tag) + blob)
    print(f'{joint} local {"xyz"[axis]} range: {max(values)-min(values):.4f} -> 0')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('target', type=Path)
    parser.add_argument('--joint', required=True)
    parser.add_argument('--axis', required=True, choices=list('xyz'))
    args = parser.parse_args()
    if args.source.resolve() == args.target.resolve():
        parser.error('Use a separate output file')
    convert(args.source, args.target, args.joint, 'xyz'.index(args.axis))
