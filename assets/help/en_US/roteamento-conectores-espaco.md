## What it is

The program works out the routes considering the allowed sides, the limits of the groups and the other connections. It tries to avoid obstacles and crossings between different relations; connections to the same parent can share sections.

## What it is for

It keeps the hierarchy readable when you move or resize the blocks.

## How to use it

1. Arrange the blocks leaving corridors between them.
2. Adjust Incoming and Outgoing if the path is longer than it needs to be.
3. Check the connectors after changing outlines, padding or dimensions.
4. If a warning about lack of space appears, move the blocks apart or allow other sides.

## Example

Leave more distance between two departments so that their connections reach different parents without going through the same narrow corridor.

## Tip

Free space usually helps more than reducing the radius: first separate the groups, then refine the line.

## Details and limits

- The search looks for better routes, but does not guarantee that there will be no crossings in every arrangement.
- The padding and the outside outline of the group influence the limits of the connectors; with an outline only on the cards, the group is still their reference of structure.
- When it does not find a free route, the program keeps an alternative and shows that there is not enough space.
- Routing does not automatically move the blocks.

## See also

- [Incoming: allow on the top side](help:CON-01).
- [Outgoing: allow on the top side](help:CON-05).
- [Group padding in millimeters](help:BOR-22).
- [Change the hierarchy without automatically moving the blocks](help:HIE-16).
