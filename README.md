# Warehouse world

A 3D warehouse store generated entirely by one Blender script, `blender/warehouse_aisle.py`, with a GitHub Actions workflow that renders it.

Run it locally with Blender 4.5:

```
blender --factory-startup --background --python blender/warehouse_aisle.py -- out.png cycles 32 aisle
```

Shots: `aisle`, `checkout`, `entrance`. Add `first last total` to draw part of a camera move into a folder.

The store is fictional. It uses no retailer logos. The pictures in `blender/tex` are packaging prints for the boxes.
