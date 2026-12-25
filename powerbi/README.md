# Power BI report

Open `HaulFleet.pbix` in Power BI Desktop. The data is saved inside, so there is nothing to connect.

| Page | What it's for |
|---|---|
| Overview | How many hours were lost and to what |
| Causes | Shovel queues, refuelling and time of day |
| Routes | Which routes to fix first |
| Trucks | Uptime and speed for each truck |
| Late trip model | How well the model did and the riskiest trips |

You can filter every page except the model one by day and loading area.

The main measures:

- **Hours lost:** time over the usual, on late trips only
- **Late %:** late trips out of all trips
- **Availability:** share of the eight days a truck was not down for equipment reasons
- **Performance:** usual trip time divided by actual trip time

`HaulFleet.pbip` and the two folders next to it are the same report saved as text, so changes show up properly in Git. If you open that version, press **Refresh** once to load the data.
