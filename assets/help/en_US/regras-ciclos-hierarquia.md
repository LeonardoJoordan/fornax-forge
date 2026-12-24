## What it is

The organization chart validates its relations: a block cannot be its own parent, have two parents or form a reporting cycle.

## What it is for

It keeps a consistent tree of responsibilities.

## How to use it

1. Set the parent using the tree, the Parent field or Connect to element.
2. If a message about an invalid relation appears, review the path of the blocks below.
3. Remove the old connection when necessary and create the correct relation.

## Example

If Coordination already reports to Management, Management cannot start reporting to Coordination.

## Tip

Before moving a branch, check whether the new parent is already inside that same branch.

## Details and limits

- The program prevents cycles, but does not judge whether the positions suit the institution.
- Several blocks can have no parent, forming more than one main branch.
- Position on the canvas does not create a hierarchy by itself.

## See also

- [Drag blocks in the tree to change the parent](help:HIE-05).
- [Connect to element from the Board menu or from the structure panel](help:HIE-08).
- [Change the hierarchy without automatically moving the blocks](help:HIE-16).
