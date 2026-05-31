| ID         | Road Name  | Road Type  | Side          | Elevation | Near water? |
| ---------- | ---------- | ---------- | ------------- | --------- | ----------- |
| 34568791   | Via Regia  | Road       | Northern West | 69m       | No |
| 1374488014 | N278       | Road       | Southern West | 78m       | No |
| 41938392   | Cannerweg  | Small road | Southern      | 66m       | No |
| 41932907   | A2/E25     | Highway    | Southern      | 57m       | No |
| 41932798   | A2/E25     | Highway    | Southern      | 57m       | No |
| 41970542   | Bemelerweg | Small road | Eastern       | 79m       | No |
| 432432704  | N278       | Highway    | Eastern       | 78m       | No |
| 41979016   | N590       | Road       | Eastern       | 64m       | No |
| 41979162   | N590       | Road       | Eastern       | 64m       | No |
| 42003549   | N2/E25/A2  | Highway    | Northern East | 50m       | No |
| 42005643   | N2/E25/A2  | Highway    | Northern East | 50m       | No |
| 8423031428   | Hoge Weerd | Small road by the water | South | 50m       | Yes |
| 865346647 | Maasboulevard | Small road | South | 54m | Yes |
| 41937031 | Rijksweg | Roundabout exit | South East | 57m | No |
| 42022557 | Fregwatweg | Road | North | 48m | No |
| 30975745 | Bosscherweg | Small road | North | 46m | Yes |
| 30985236 | Brusselseweg | Road | North | 64m | Yes |
| 31505597 | Mergelweg | Very small road | South | 59m | Yes |


Exit nodes can be visualized using scripts/visualize_exit_nodes.py

Reasoning:

Basically, there is no real research on what exit nodes to choose
specifically for Maastricht. Therefore, a simple and logical approach
was taken: simply take the main exit roads from Maastricht, and where
the Maastricht border crosses them, there we make an exit node. Exception
was made for roads which are too small or have too low elevation, or are
too close to the river or a water body.