import { describe, it, expect } from 'vitest';
import {
  findEdgeCollision,
  findGeojsonOverlaps,
  findVertexCollision,
} from './geometryCollision';

const CHANDIGARH = {
  jurisdiction_id: 'chd-1',
  jurisdiction_name: 'Chandigarh Municipal Corporation (DEMO)',
  jurisdiction_code: 'DEMO-CH-CHD-276386',
  geojson: {
    type: 'Polygon',
    coordinates: [
      [
        [76.74, 30.70],
        [76.83, 30.70],
        [76.83, 30.77],
        [76.74, 30.77],
        [76.74, 30.70],
      ],
    ],
  },
};

const CHITKARA = {
  jurisdiction_id: 'chit-1',
  jurisdiction_name: 'Chitkara University, Punjab (DEMO Campus)',
  jurisdiction_code: 'DEMO-INST-CHITKARA',
  geojson: {
    type: 'Polygon',
    coordinates: [
      [
        [76.654, 30.512],
        [76.664, 30.512],
        [76.664, 30.519],
        [76.654, 30.519],
        [76.654, 30.512],
      ],
    ],
  },
};

describe('geometryCollision real-time checks', () => {
  it('blocks placing a vertex inside Chandigarh or Chitkara', () => {
    const hitChd = findVertexCollision(30.73, 76.78, [CHANDIGARH, CHITKARA]);
    expect(hitChd?.jurisdiction_id).toBe('chd-1');

    const hitChit = findVertexCollision(30.515, 76.659, [CHANDIGARH, CHITKARA]);
    expect(hitChit?.jurisdiction_id).toBe('chit-1');

    const safe = findVertexCollision(30.525, 76.659, [CHANDIGARH, CHITKARA]);
    expect(safe).toBeNull();
  });

  it('blocks an edge crossing a locked polygon even when both endpoints are outside', () => {
    const crossing = findEdgeCollision([30.515, 76.650], [30.515, 76.670], [CHITKARA]);
    expect(crossing?.jurisdiction_id).toBe('chit-1');
  });

  it('rejects overlapping/enclosed polygons and allows adjacent shared-border polygons', () => {
    const adjacent = {
      type: 'Polygon',
      coordinates: [
        [
          [76.664, 30.512],
          [76.670, 30.512],
          [76.670, 30.519],
          [76.664, 30.519],
          [76.664, 30.512],
        ],
      ],
    };
    expect(findGeojsonOverlaps(adjacent, [CHITKARA])).toEqual([]);

    const enclosing = {
      type: 'Polygon',
      coordinates: [
        [
          [76.650, 30.508],
          [76.670, 30.508],
          [76.670, 30.524],
          [76.650, 30.524],
          [76.650, 30.508],
        ],
      ],
    };
    const conflicts = findGeojsonOverlaps(enclosing, [CHITKARA]);
    expect(conflicts.length).toBe(1);
    expect(conflicts[0].conflict_reason).toBe('containment');
  });
});
