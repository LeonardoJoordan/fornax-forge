## What it is

When you open FORNAX, assistants and automations running in your user account can already operate the program through a local channel. You choose whether you want to use an assistant. FORNAX does not start an assistant on its own.

## What it is for

You can ask an assistant to choose a template, fill in the table, set up the output and generate the material. You can also follow the result in the window itself. The command line and the MCP server can create and change templates and generate material from files even with the window closed.

## How to use it

1. Open FORNAX. The processing log shows whether the channel is active.
2. Ask the assistant set up on this computer to do the task.
3. Follow the changes on the screen. Closing FORNAX ends the local channel.

## Example

With a certificate template open, ask the assistant: “put the students from this list in the table and generate the certificates as a combined PDF in the Documents folder”. It fills in the table, chooses the format and the folder and starts generating. The progress appears in the bar and in the log, just as when you generate it yourself.

## Tip

Programs running in your account can read the table and capture the window without a separate permission for each app. Before using an assistant with personal data, check whether it sends information to an external service.

To let the AI help without seeing the data, check **Settings → Hide the table from AI assistants**. It then sees only the column names, the number of rows and the length of the texts, and its previews come with scrambled letters and no photos. The generated material comes out normally.

## Details and limits

- Communication is local: nothing goes through the internet or the network. Only the programs of your own user account can connect.
- The table data stays **in memory only**, as always. The assistant can read and fill in the open table, but FORNAX does not write this data to disk.
- Hiding the table applies to what the AI asks FORNAX for. If it has access to the files on the computer, it can still open the original spreadsheet or the generated files.
- Warnings that normally ask for confirmation, such as generating more than 2,000 items or exporting images of a template with links, only go ahead when the assistant confirms explicitly.
- A protected template still requires its password to be unlocked.
- Only one FORNAX window at a time can answer AI control.

## See also

- [Top bar with transform, guide and history controls](help:UI-02).
- [Number fields: type, drag and Shift](help:UI-19).
