/** A path between two stops, as the server encodes it (`track_shapes.encode`): latitude first, five decimals. */
export function decode(text: string): [number, number][] {
  const out: [number, number][] = [];
  let at = 0, lat = 0, lon = 0;
  const read = () => {
    let value = 0, shift = 0, byte;
    do { byte = text.charCodeAt(at++) - 63; value |= (byte & 31) << shift; shift += 5; } while (byte >= 32);
    return value & 1 ? ~(value >> 1) : value >> 1;
  };
  while (at < text.length) out.push([(lat += read()) / 1e5, (lon += read()) / 1e5]);
  return out;
}
