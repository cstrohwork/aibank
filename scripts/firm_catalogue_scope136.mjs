// Firm-only source comparison. A master-index filing date is not a portfolio date.
// This evidence never confers approval, including when every known file exists.
const revision="b8000120eb9495b92ea145f54408b43a7cc585df";
const root="CapitalSignal/data/history/",period="2026-09-30";
const ok=(x,m)=>{if(!x)throw Error(m);};
const sources={
  2:["648c36f8c7664530a73dce8011b9b63229dcb44dd2600346bb18651bff1978bc",248469,9625,"2026-06-30"],
  4:["3e6fd14b055c92ca2a5201ab6f6fe1b46a437d26c2c9223d69748d2bae1b84b4",118750,9566,"2026-11-20"]
};
const rolePin="54a1063f7ff199fbf190708880b89f7e177966e3baf23dc727a81701035d35ff";
const missing="0001920405-26-000001";
const file=a=>root+"normalized/13f/"+a+".json.gz";
// accession, Git blob, packed SHA256, decoded SHA256, portfolio, amendment, rows
const pins=[
  ["0001910210-26-000004","27e5b1d8e013d6c08c49acffa5019ebab6b97b1b","f7ff98c85fdcf56db6932551e5069a81839a841bacedb75e784ba6bf4642634a","98de06f5cb22c48bd57d19aa0af9d137be9d15f2a8c9c3e5ecfc05267a97b727","2026-09-30","",114],
  ["0001910210-26-000005","709b0b3ddd1e218a2572248e7cd1869e5b625f53","8d08915345b832a747416c7ec59d6af09dd45357a8decd752882576e1d19de45","e25402f8ee44a542d45121a7773ba1dc32b67c46f3f229b62b30ddd983c45a8b","2026-09-30","RESTATEMENT",114],
  ["0002051613-26-000006","282091afbce06a9543e6a8f5180ad4d64c43f0b3","595ae6412425ec57489f18031499dec7d03436375e0d79713a72b688f335213b","b12e26fd565b1016acaa5651241dc9c40fbd9f407fab3520050913fb515298a8","2026-09-30","",62],
  ["0002051613-26-000007","42082de995fd8595803634fbc91f93059d80f251","d41da30cc8aea78eae72564689f7dc9dc965b0cb41945bc9a703854b7f78bab2","c1b6395ac9442cf85113d1269b4858b16b2029bfc2892e8504eabb23a11beaef","2026-09-30","RESTATEMENT",62],
  ["0001008937-26-000006","5ed46ce139067b65ad4b145fb07296ca307b7e43","13a5653f2a6c17f1cadbbf0835cfc7eb233fb807ec3c1b72c8fb55fb314e6ac1","964b6771fee05c5ef76e23ebd5d3f932ba1e0d2a50adcb6e55117045a48141ef","2026-09-30","",364],
  ["0001008937-26-000007","e23806ed9f85d5f8da28912a93bd7e53352e2019","e2a51f0299499946f777931de42e4a3baeb23c50e791c59d1324ea25af7166f7","d3438b00be31eede63cc078678a00b4a8aab1ddef13dacac62df5ab410720e48","2026-09-30","RESTATEMENT",926],
  ["0001689470-26-000006","99d8f663c01a45608313e0b9dd52b980f9059a47","d0cbf97c3a66332b147e152cdcf627ddd2977c7cc2ce610bfe89095b404f6ae1","18dab3fc2826d9280424c765c54888602662527b2b101d280108cd11014be3c7","2026-09-30","",125],
  ["0001689470-26-000007","c9eb44b5d1d3423fc7562a0193e1c8fbe96838d9","93179f10cde297823b424163ab6477899eaadeb7fcf3a725917cbf727e536d54","8878232dd401e22e2016e2c017c8b9fa242e0f50677cc40b39d6f86ed5be6eb7","2026-06-30","RESTATEMENT",120],
  ["0001573767-26-000017","0468e28e88026cee8b738aec0146277efb4c0066","29d725da59613655a154e9fb26396ba8925b76c8c51c2267120724c56611b722","5fdfb858b58fef033b1e164236315d5970f47f816d722dac9d4936af528be470","2026-09-30","",14],
  ["0001573767-26-000019","3e37c2dfc30d1bf73aaeae25820fcc2b3acd92e3","8de3b193a53fbb162829a96d137200feccb4fa5f338a6df96e868f91d00094cd","101ee950b24a1827b0545ec333524fd6b6d971d21a07f739362abec164508ceb","2026-09-30","RESTATEMENT",19],
  ["0001908219-26-000009","31b6bfeef71a137829c6630dcdf84e6a48b2a1cc","c14ae1ec11b2b9f2f42dc47283e8afb1c8ab81174ad188aed4caeddfa9112ed0","d2f9b3cdfdd3d03ea64ba6769ac15cc5ee49208fae93088704fe8d8caaeb2658","2026-09-30","",121],
  ["0001908219-26-000011","f67ce475f5bfcf42af39edb3b31e7828e5dd2b39","863ab7c297f1a8c2a162601252af46c93b29e3b0eedb625a89bdc2c76bbab6ee","82494c60ddce572a11f7d45cc0460dddcebb19dda4d97b6f30eab08a2adbd85c","2026-09-30","RESTATEMENT",120],
  ["0002083977-26-000007","d9925b4d967156f7292e343ae82c3be85d2c63fe","66b8ceb9467952bd0de2f5809b5c3932578fcb60e0a6b14c55ea9598399ef415","2226c4f3624bdb6879ec23e4b57b171f1152a70246bc710517307164eb9ad108","2026-09-30","",72],
  ["0002083977-26-000008","ef6dad8e57c146b953332c69ce429bc3194ed47a","235c309d7e2127c16a4364db6a19e2cce12568cacdc8ffe68e20b1e344030deb","b696cba1a03a92d1219db8d41590d135e06ac497760076ef62c347d8716d2f45","2026-09-30","RESTATEMENT",72],
  ["0002060114-26-000007","1c12a31e528da7c45af45eac9dc5636b758a539e","f18bd0bc7b9212c62e5d2c1447661508f1f95631de15c15fa2acb235d79a1f39","beb3726cadd89ee0ea313101c03626ff682141b452c3fd8c3d48fe9fb3701a6b","2026-09-30","",259],
  ["0002060114-26-000008","15d3ac08597fe524369543719267bd79831441d5","c461fcd290fe5e18157e36036b9d07aa4a02b070c7e8822899be57fa689399ff","7cdb3c7db347c3c5e5aed74c6d000f7d1cb735618690435e40a9f28007594519","2026-09-30","RESTATEMENT",67],
  ["0001767080-26-000005","ec3c02752a32a199b8908ac18993697fd88d426c","53ebc074ebdf1662feb1540654c5392bbd85e1feb9646191a1a13441631383e6","dd54802734d20e2b7462737369e601212d60af39a1c946c69eb11a48437953f2","2026-06-30","RESTATEMENT",172],
  ["0001767080-26-000006","9b00d4928267328cee13f362633bc3477856444e","2c0c09bced480da90267933acca3e70cb67e6ce5db3d44d83e36496e1116e49e","9a878e5112202a38bdbc6f6752da17eadd109f25b423d2dac5cc08f87a773f73","2026-09-30","",170],
  ["0000882119-26-000008","f9cef0366ed15b66b3960fade7bfe9daa879d26e","8a0123d870ec5b4a8881bec47ecda729e7613ede85873d104827b1de3c13c1ba","aedea272ea93a5e4d5caf4c8a0a6e1378dc96b1e1e70db56441b89d9a32abff7","2026-06-30","RESTATEMENT",110],
  ["0000882119-26-000009","18fc09da560c6d5d15b497c0b7c0d3361627aca5","5fd6d10eed4952670c981a73d0266619cbe1df3fcc5d7473cf31b952840eeb2c","a79abd543312913d13e7c0409ea9840f4342a6993a2f9f6aca899b9abe31e7d4","2026-09-30","",116],
  ["0001024431-26-000007","9f5c782a48fe245d73cf97ea797848b7fade07a9","bfe47f187060937418d5f9354dcfd2b7958da7fad7a8d907b09d95743be3a189","02c58b9c7a21dc8786a20cdce3166917ab7233a1912e627ebd5e9f9fb57c9819","2026-09-30","",16],
  ["0001024431-26-000008","3dde868a54e3c7c1f1f16bceb64160f1c6ca4bf0","e63370f9528b4d3e8265807653b00965e6ccaf4c77f32851767710d0ba756ebc","cb2bc3f1d2977173d6068e6b6e9d00bc7c9f5c43749d184792875a684ea4cb97","2026-09-30","RESTATEMENT",16],
  ["0001779506-26-000009","851d123a3f34a94083108ab2d67e6e2a2eff7029","10d1e71a335b1d1f1090ad79dfa07e9ab04ad18531dcd602d41299bad5c51c55","809f5c9a4cf819c8834c10711e82d12449c2aee0a5a85d46822787b1616e9ced","2026-09-30","",69],
  ["0001779506-26-000011","01f11eb13df3d50d09329513ca637c1c72d446b8","af99ad61dab448d381f08fdb992017e1b93b0c6d478b5ce6629f8fca595a124c","dcc65b8b6222cdf0aa8d0015376a6651084ad91e208fd02933e0f78860162b0a","2026-06-30","RESTATEMENT",20],
  ["0002040317-26-000005","cad720696a286fbeb836e170796a30d31013fdaa","d1eacab97dbcac7363c2dade5708041ed9cfce83279d01dbe96fcf1eca3ac51f","72df7e0703178aed045b4ee2bf95cfa407549b81de0ac811f9beccf7538fd825","2026-09-30","",78],
  ["0002040317-26-000006","ae4ba303e5e0608ab3cc4bc29623c39094fa8d3b","13a451561fe84e729aead8db178b3df999921351c1815cd55df08e682e8cbe52","7341b00d36de7ac71d9ebad2ab88f2a1062625df29d3ab1f15b1ccf2521bd4d2","2026-09-30","RESTATEMENT",78],
  ["0002064329-26-000006","12888b188778527b5816c51f314cbe976d35d1c6","d2261445789d4cb6f81552ee376c659015579df0e2cb59b5af08cd30cf445792","89781ab5c30e9908a4538049b35d81a246fd3597d60c51633d576cb55af9bc0d","2026-03-31","RESTATEMENT",71],
  ["0002064329-26-000007","b11b617e70a8266622f83a720e51ea98e6bacf68","21627928960c2dd37b6257bcb4cafd28ec99ba86163e5b66f7474ad64d799aea","811ce5dd33cbdc6a4e56a3c1855715ed6c0f015ac1ef92bbfde44b3fd4099bf0","2026-09-30","",75],
  ["0002026645-26-000006","b76941f8881dab81520e4336870311bb2248e641","23ca9be78f832757beff1c57b7466c6cd3f08a91ad0e816bd267b75b913163ff","a44a4db8bf21bd03be6ffb3bb80961d2307687baf46add0d0227fb2b34eecacf","2026-09-30","",353],
  ["0002026645-26-000007","f1630be03139dab55c7336085cc3bbf006b1468a","beb4e1805be00f92e662c2e247642bdcb389c6679ef18cf3a371304f8897570e","2d182483164c22307fc02779f0d9473976c86cdfa3195cde19e8adc881c72c31","2026-09-30","RESTATEMENT",353],
  ["0001420506-26-002526","89aacc7b9164d920882de039b68aca24c90d12ad","a3a237620a141ec2c445be8d9d1b4f3fe3a5305f903b19e207a0e05c3aa16486","42115e3117146ecb9ff9535a7fe0fc14d823a5fade9de8043138591b859af583","2026-09-30","",89],
  ["0001420506-26-002531","c7001212825501e1f0289f9d5b3526d5396a42a7","71ef0bcf8046ab0ad3d4b93550ab9d11fc96aa8c074bc31ab934dae7885e0e45","9ff88d52ad936e338b822d0f1e72959ae6d6e275d127cd56d79786e2f9218487","2026-09-30","RESTATEMENT",89],
  ["0002056690-26-000011","dbdd90357a909377982daed2a7454bf3be2fd621","15c002b45b6ba4625582686063eaf7f58d1241391896cf4b0068f68c86d624a0","04ec763ea52fe0330f3bc800a34f68885390b5375de49a9aae0fea6a02944faf","2026-09-30","",194],
  ["0002056690-26-000012","af02b15ca3848b2ea158c16ad471e6d16d8a0d1e","e20848c30931892844affd53d5c504c58947b82e8c0b320d3f04d767ae7de07b","268b5f227bd2bea78be3aa02b1bd84e01b1948120c691cca8c5d52702464dd15","2026-09-30","RESTATEMENT",194],
  ["0001600151-26-000010","40d281886135e01690e65bc09f8098a944e8a51c","b8855fb26ea3ccefc18195fb0adfe170067927d518f7e3ff83ad2a8cee73d5ce","425a6a24ca9333863dd2d3f1b5ebb20432bc68a6c6d5a2dc1aa2ac93d19dd379","2026-09-30","",362],
  ["0001600151-26-000011","0a66066cf04f45ad46a55aea6223585d08f6e0e9","ff4648e5c14efe668ad735708622ba6bb57900400dba7e14cd3f6750d4ade5c1","27c0b7c5615c731303694240f90fce2b8e76a7df16a408806de5a38f8da3c1d6","2025-09-30","RESTATEMENT",356],
  ["0001663224-26-000005","523f44fd3645810219881833736d1c802d0db79b","8e6bd1f6b0a870c4f5a9b913cce0a22b2cc6532f2af6d561670b777dfaafc092","9f9662b360433b94bcd2e5ad70c4bf335af01a556e593b30f211c969890351a5","2026-09-30","",1192],
  ["0001663224-26-000006","df250f9cdc537910adb0df1ef82cb0b3c0c1e9ec","a4f3dafac1bdbae42f46c984be34494de7034608271211eb97513f90e0e362e4","edfe05504480fe3401437c36c302940b449994e232bdb7b6e6353f13ecad9527","2026-06-30","RESTATEMENT",777],
  ["0001104659-26-125007","625411046f42e93a785f385b0a8747039bc17a68","953cb09c568c39c19f9dbbe00c04ca575b4e4b288df42c57df7c11779e58f710","cbc80c31ff0ef0db2a1005675161eb1e50c127f9c0083b790a25ff967e1f11c1","2026-09-30","",16],
  ["0001104659-26-125011","5203b08a4b65a9bcdb7b4aeacd852db204e5722a","b9d7cf98b9b284e97583a4293a58ccf45acd01e559a869c789bdc09e515c8a14","68b3f52e054b22269ce957b719279f98897d7caf63a3eecea77fe4297f72ac87","2026-06-30","RESTATEMENT",18],
  ["0001730386-26-000006","e4376a3823df625bc62f93855ce7e6412a413b76","0a901494a2c7644004e67d302737894517be3b4673040c2aef16ebb0bf36beb0","3febd99f2b513792d0b076085c1b2e89a69545767d09fef046b5a644a7686eda","2026-06-30","NEW HOLDINGS",192],
  ["0001730386-26-000007","b0470c0bdcd1f8e06629f7de627b37d71a44ce3c","a4a4bbc6c3df065fcbd7033f9332b5e2594813f71dd1b7a7b918e299a498bade","90f8a3a5a4cdf1f7842bc99c6c24fd6ab01ba387f8790341161e0a8ebae0bfd2","2026-09-30","",190],
  ["0001475045-26-000010","758d92b69d2825372f6c571f0067fd27845076f3","4810f4fddd4791c64c1c7e8c8113a3e13944f672fd1541764f922ea40df8ec44","24fabb467f59cd545ba406bfb92a0ea4e13d83356775f9c065c457b926c33e42","2026-09-30","",1522],
  ["0001475045-26-000011","c72c25b1b921a7bac657dc7c904e450a456cbdae","19257e1109baec09ab61a881e12342858c6980bb419d9a263be49244b710b3ed","ac8ce1b83a0ec189c7a6215379af7e5312d0ea45b2b579340dcdc1ef37309b9f","2026-09-30","RESTATEMENT",1522],
  ["0001557485-26-000006","520fc2619b01467b12223f516ca5877cb6aed680","d00605f85627d1429c8af8ea430216ef082e9dd9ee5acc33aa11bd625ac3c02b","3040ce926983ca11ba5bfd630842341fd55fa0641237fdeae083e14411719207","2026-09-30","",495],
  ["0001557485-26-000007","5dda5ccb7aa37a8b0dfca82d5611a2a73af7859b","3e13c5c4309a7863bfd2b0ac9c36b64c38c4f8b8218f222646f4fb4e023c3537","8baf38fd2cee838845ea4a9b9ee30064831ea2b674f8a97d284b7d268aa82199","2026-06-30","RESTATEMENT",468],
  ["0001951757-26-001870","974c400a5a503ab6cbe7e65beba139a4f2e9b13a","3f182979ba2fb2e56c1ef622a06d9005c6d373f90b393d706df7aced8d018bfc","2a18eb07c2641a512eb56cfdb62da8ae52ad22032f7f253130a67b942a4d39b5","2026-09-30","",118],
  ["0001951757-26-001871","cd62ced9835b4c23bfd403715f978d601a141cfe","31b07f49661219b700cc401a812aab208fd66cdbea761c7100377f6431835384","3701c4b9e64927c75bf0d7ab42a5cf9bf6fc7f12f151f87e666c479d61c66383","2026-09-30","RESTATEMENT",118],
  ["0001081019-26-000022","94bea4c9174781f0da6f3afaaa7dec3726eb7b4c","de91f118324b72d89688d61d1dafa76c4e288ef40fdde6dc4218f257f6178f64","2a0b346a874d80db63b393ee5fcb5792d2516857d2549df3b5a37aef054b1fec","2026-06-30","RESTATEMENT",3004],
  ["0001081019-26-000023","18680ca7646117f390bb9b75d0420b3805667d2d","eeff17e83f50623c56c0a9b2f2fdb9efd24f8887ba0785ffbd15a71a4921ff03","b277f86d46e409f447594c58876eb3c08049fb9a22d08039763738a4a98c757a","2026-09-30","",3002],
  ["0001193125-26-459706","035032935e9d8b44e392d0fbb994590068eb172e","64558fcf8289d14f6539e71060fae152ecfdc73a9382fc747169e7f0d6d62428","7c1ec5691e9979cc11975b5f11b1eb87be8f05ff3ba00e428f317fdd7e691d59","2026-06-30","NEW HOLDINGS",1],
  ["0001193125-26-460210","f1d849c80e6793ce11db252eae8dee3f705d5a65","0fbf58cb225381be921f535fb4b8f7dca3d6ac5113e5009bd5a1bdad1701c02c","d2000d5c3d3d095f3851c9433100778dfbab111bc4d05b7fec203314547dcf58","2026-09-30","",4],
  ["0001764403-26-000005","545096e3f526c2267f4fcf7cd707a9c52d70ffd3","0449628412de57c8ff3d9196d87603cfcc9106a7c33681ab0e79f8d335883733","71e282a54fb4aacd3dc7b448ce92b966a89ac7e36a2294043664650fe0749278","2026-09-30","",16],
  ["0001764403-26-000006","e55c2990c638f2cbc0c1fa87229d0127bcb357d4","41f2ed03101c7925fddc1890afeef43e7f87c9dc329eb339fcfa361652b0ec95","f50cad1fe690e5c0ebd634bc1b1515f7af7d9b6d2d831cd5ed72c0b728b5b8b3","2026-09-30","RESTATEMENT",16],
  ["0001791621-26-000005","463332b5f6ab507e587cdfe3b59ba3e61bed2b22","7fbc4047618abec53e909f9b484d2aea60a1be1b0af0cb3a320634ec0fff3bd8","dd40663dbd9ee6f826af8f17b233b3a096765de6b40733e4f200bb930fe2b010","2026-06-30","RESTATEMENT",7],
  ["0001791621-26-000006","b181c8f3e1ac46189b33d173a153296490f618a3","58478ba0aa304f26ced74f71c37942b07bb62b70124defef20db602a88577ce3","0b313eb1a2e643ac34514ef14eab8522a145874d6d2fcd5cceba96859f47ee43","2026-09-30","",7],
  ["0001104659-26-128009","538bf47c1af2816782115fc7689950d1e54e4b58","67860edd28301fc22e97dbd13ea9cd38363870a2f8e2220561b397ccc688e600","fbc8e5f87e8bf18ca824626bc3a4840ed3b5a79cc822833abcb63fa12cdb5ef8","2026-09-30","",5],
  ["0001104659-26-128067","9327d78fd3ec952605eb8983d77632536f086cdd","11b4ec2002dd9dcea7a65a0baa8247eeace001235b39de514a57a82daf573126","be32152141764e4f2cb8ef5aef2b710920b6d05f802f7235e295b4e4cd4bde3e","2026-06-30","RESTATEMENT",5],
  ["0001172661-26-005426","a7e2057989b0bde777cda8b5374ffbf232e12d9e","3f3d23a438fdb2e454b2fedf143ddce953ff7270bb0f5ab678be19c97321bcaa","0789edff9e823ab18ab79e240e6abec9752106a3ef4cf6d65be2c2cfd444718d","2026-06-30","NEW HOLDINGS",1],
  ["0001172661-26-005427","adf054745bd58977738c7f3594db8c6a1cf60133","d4a048a27621eee2d14b2a501f776987b7badf90315dd7f90be3872964afb5e4","0b6d7b48d6830ad7a8a25f8be83de6c160c5be7d13dcd55f7765a512dbb79d86","2026-09-30","",17],
  ["0001940272-26-000033","6788bf08d8e5b479e3b585e984eca5338210af53","5a6ded7f443a628468de079097cec003984a562dd7b087a837670ece26c423a8","4694eb7e5a5f62082e1c29006ba9b6ec8f13b210fee106661287d503d4a0325c","2026-09-30","",266],
  ["0001940272-26-000034","484ac96823375c82a968dc16a2ba073cdbf61a34","be36a2a91d987e1bf9a9a2642e823a8ae51429f990f66473c36ea03d30dfb5e8","4afe57ab6b181a64249941777a01056d900946a320fa60ef966b0cc94675d992","2026-09-30","NEW HOLDINGS",6],
  ["0002110046-26-000005","693db06c2a1c077ac1d13924ef071c7ab78e0704","cf8bbf22a882c8a3cca97a7b499d50c2da9483b7096f87e336283fe0ff7bbdf4","55fdd8f2c8d4dd731fbdf0821fc6d27e30d6a407ce285e949a239e204d7d3ad1","2026-09-30","",50],
  ["0002110046-26-000006","071707e59f801cf63a477778dd7f8af72e8fd483","fa0ba9411e5bc36b67009322496ace7c6f8370489f485e14eb7a68d1c93ab403","4bcd1390dc995440e1e50cac3b0b7ba27a11f80fe045b0bad177b7160550790c","2026-09-30","RESTATEMENT",53],
  ["0001021944-26-000015","54027ebb749f6fe7b3ef2de134e7ca244ab64c2e","0d6ca0b721b715cb4c7cc8480c89ebedca5b36ba6fa586b172f9d3c2507e695e","54876ea8ee8ba46379842f47e0c9fcd43835d76afcabe0a3357d6bc88bbead31","2026-09-30","",190],
  ["0001080107-26-000007","4b528234cf18e0d31f96e18412e02f2c87e828a8","2ea1ee7791eddb0c0aa0d158245648c56fdd3e22755f1286b3fb71fb4f217259","8984f38cac18d258e188b9d1187ac110845ba083dcb3e438aa377c4d6b2348e5","2026-09-30","",1605],
  ["0001104659-26-119380","9af81026d94e9c33ea6137565019375c8abd348a","9f9dffbafb81c73895e8c32eea9a60ec1fd1c0070e2a44970a0005d1dfe35f05","880660e9b7c83a07ffe2deb10acfac15ae1d86cc19b34f0a0492ce48ca0056fa","2026-09-30","",557],
  ["0001540944-26-000005","9dcb6eebee0db8cf085414d6da11c81f9eaf55a7","5ce31671ec33b26663454aa974ecf6281a2b42d7b7f7a38d68c0f942f917a35e","d3aea4f8259e230ce6b20cee675b1395f85462679ffb889db8913301808f549a","2026-09-30","",158],
  ["0001664656-26-000006","c57724577bfd33760ace60983579142decd8f621","6ac050d5ed5cd148a7bb5a044d9bafc9c336e69a2d51dda8c5dec20b9210d954","d1dbd1e79103314a43649c8cb3eafb2c01e420f1bf9c54ad3893cae96f314915","2026-09-30","",119],
  ["0001789310-26-000004","727427d54384d63a9dc77fc178818305736b40b9","2cf8f4aa18afcaad659a20f2965fc1c3b828b302ec741410c0fc0ec1494fd7c9","7cb3df3dbff4ef98e282e39dcd9aa1b775d02075d0226c61f91cff0e8d6a3e18","2026-09-30","",95],
  ["0001894921-26-000005","689daf0548194e2c556cf3e557b9c4d2ccadcaa8","c039060f611605587610f4ed6614bdcc648bd6d865ddc4b570d901a34a51dd35","3064696d7bf922762f9ebc24169003952d1603a35d7aece42ded3023ca148c76","2026-09-30","",106],
  ["0002003557-26-000005","ee431eade2ed9ae663c1037fa90eb90023d979be","65fe681bc17dc455fb2a6e088112def1478835f7d6a3e97821b20c5613b6c788","2d991545d99af223600375bace8f55309a49f4287f1ddfe9b325aedaa4574d00","2026-09-30","",288],
  ["0002012031-26-000005","177eb69e88e4c4486d204817aa27d213eff7b044","adcd4eae2bf153eed8af3da0442e4629458baf0525adf96b291c66c3ef70785b","8e81ca9207cf5395912a8bd121247e45c0d1a965e04e4794cf4223098a52065b","2026-09-30","",908],
  ["0002015721-26-000002","d6a07ed3a9739ecb2f673f62e9ced355a8899b15","47ce4de50e55f56a50ee77f8129ecca09381b086eeeed2e9342ce2dc28f6251b","4d74e15a83d3964282797c987d5fdcedbcde3de8533ab4ec498d9d02b2764807","2026-09-30","",218],
  ["0001481045-26-000015","a4101c907a98efb7b132b5dd46fba90cfa1b4eb4","6d12a6ca904a8e123b7aa3b3f12e88269861b87013d66cb254d1a2aaa42e4fa9","5322b049971b935bb1f87ee4aaef07c8c1bc195e938c400dea876c9e0074936d","2026-09-30","",1641],
  ["0001696731-26-000004","3389c8ca4b5fe517d48632b300a052ad97b5c6f1","5d337e4a6b3345ed0ec2c7991baf36ba1d3975a6e57377a0bc174d61ac5c7c65","192f16bb9e3930f8e0b62b0bd07cf61a2dab5fa0811f6790b28605bf23943354","2026-09-30","",58],
  ["0001705819-26-000084","a895203b5f60188911254a02bfd323beda527087","432d29b67e7c9c80e7b584bedcc2ecf7bb8cb2b6591b68c8aabd9b420565bf1e","f2f4a90101b7b14af09c378e6af75a3c657d73b88303a7e11246694b7e7ca01a","2026-09-30","",71],
  ["0001764970-26-000007","b914e49c333ca112bca9ed9150b7df282a3c1aca","8b8199eadf544fc04c845cf4a3adf995b611c86512da28d02fed12d4125f5419","a443c58b9f9a0ff196b393fca4b36ddccfe574dad9335d2d95a9ce943d7730cc","2026-09-30","",392],
  ["0002012674-26-000006","292f9e87079b1f1dbf4f943fa8a37c4d4a0a0351","c4d6a3f5c6af3ac31e866e4278669980d125ad9d48149c82de36005c60a3da82","c7724b15f49edcaf5c7cb50928a5ed002d3015ed8f94728632c5b4c3cf3153d2","2026-09-30","",125],
  ["0001386935-26-000006","edeab2d22224baa79082e53e0d7bbb0381926517","14f0e4adf9563c59d57dfb2306149b2794553ae3d4b9699401f3b1cdf9ccab0a","1fd9fd6b66d1a759f5fe655f30f55a9e4c7d51be759c0b83bd56355d289d72c0","2026-09-30","",576],
  ["0001398344-26-020162","4d310516c1abc12da5b298f290e5eb9ce4e454f3","055d424aef2a0e998bc79195a30631de3ebf8354a6aa2e1e91ad4dbeea0456e0","59d12c61803417de2a9ea918bd04a8ac3411b202074e872f8a2066002edd58be","2026-09-30","",351],
  ["0001398344-26-020192","6fa3c678baad90d50a0f20444bad7986bb231e76","b7ad3da5178548219024ae0f61a8475d751ca640a10c3da45fe2b9489e8df5f0","2267df9bc662c976bc8493f2519e7f3af11c080790481b5ee0035b8170a19cb1","2026-09-30","",141],
  ["0001920405-26-000006","b6553d2e7e1967de3f68d8a50d1992a66138424c","be0458c1fe188450bcbb138abb0e888046ce93babf89b1cb99b3cae8f8d50053","6efa96664610235d6a50b665205b0bf3d637efd427c8d2b8166eca76c0d315e1","2026-09-30","",81],
  ["0001920405-26-000002","d34f9fa9cd45167863b5e02ccfa8103a6eea8713","617a700f7a7b558b23ec06e370bebcb0ef85a47d5b99dcfa551f4c56ee505834","47c3b5cc226b9ca0e5dbd3ea303ed8463ff8d24150d2a63ec99443c38b249d60","2026-03-31","RESTATEMENT",316]
];

export function catalogue(io,q){
  const [sha,total,n,last]=sources[q],path=root+"catalogue/2026Q"+q;
  const meta=JSON.parse(io.text(io.read(path+".meta.json"))),gzip=io.read(path+".json.gz");
  ok(io.sha(gzip)===sha && meta.filings===total && meta.fetched_date==="2026-11-21" &&
    meta.source==="https://www.sec.gov/Archives/edgar/full-index/2026/QTR"+q+"/master.idx","catalogue");
  const all=JSON.parse(io.unpack(gzip)),rows=all.filter(x=>["13F-HR","13F-HR/A"].includes(x.form));
  ok(all.length===total && rows.length===n && new Set(rows.map(x=>x.accession)).size===n &&
    rows.every(x=>/^\d{10}-\d\d-\d{6}$/.test(x.accession) && /^\d{10}$/.test(x.cik) &&
      x.filing_date<=last && x.source==="https://www.sec.gov/Archives/edgar/data/"+Number(x.cik)+"/"+x.accession+".txt"),
    "expected membership");
  return rows;
}

// Compare in both directions. The catalogue ends before the as-of date.
// Physical extras must be reconciled against later intake, not silently removed.
export function membership(rows,files){
  const known=new Set(rows.map(x=>x.accession+".json.gz")),seen=new Set(files);
  ok(known.size===rows.length && seen.size===files.length,"duplicate");
  return {expected:known.size,observed:seen.size,missing:[...known].filter(x=>!seen.has(x)).sort(),
    outside:[...seen].filter(x=>!known.has(x)).sort(),complete_horizon:false,approved:false};
}
function security(raw){
  const c=String(raw??"").trim().toUpperCase();
  if(!/^[0-9A-Z*@#]{8}[0-9]$/.test(c)||c==="000000000")return null;
  let sum=0;
  for(let i=0;i<8;i++){
    const v="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#".indexOf(c[i])*(1+i%2);
    sum+=Math.floor(v/10)+v%10;
  }
  return (10-sum%10)%10===Number(c[8])?"cusip:"+c:null;
}
function amount(v){
  if(v==null||v==="")return null;
  ok(typeof v==="string" || Number.isSafeInteger(v),"precision");
  const m=/^(-?)(\d+)(?:\.(\d{1,12}))?$/.exec(String(v));
  ok(m,"amount");
  const a=m[2].replace(/^0+(?=\d)/,""),b=(m[3]||"").replace(/0+$/,"");
  return a==="0" && !b?"0":m[1]+a+(b?"."+b:"");
}
// Same source-row order and ASCII JSON as #771 position_signature.
export function screen(io,d){
  const included=[],excluded=[];
  for(const [i,h] of d.holdings.entries()){
    const sid=security(h.cusip),q=amount(h.shares),v=amount(h.value_usd)??
      (d.legacy_value_thousands_field_contains==="USD"?amount(h.value_thousands):null);
    const reason=!sid?"security":h.share_type!=="SH"?"unit":h.put_call?"option":
      !q||q==="0"||q.startsWith("-")?"quantity":!v||v.startsWith("-")?"value":null;
    if(reason)excluded.push([i+1,reason]);
    else included.push([i+1,sid,h.issuer,q,v]);
  }
  const lines=included.map(x=>JSON.stringify(x).replace(/[\x7f-\uffff]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"))+"\n");
  return {signature:[included.length,io.sha(lines.join(""))],excluded};
}

export function prepare(io){
  const q4=catalogue(io,4),q2=catalogue(io,2),roles=io.read("scripts/us_snapshot_roles.json");
  ok(io.sha(roles)===rolePin,"roles");
  const holds=new Map(JSON.parse(io.text(roles)).filings.map(x=>[x.accession,x]));
  const groups=Object.groupBy(q4,x=>x.cik);
  const pairs=Object.values(groups).filter(g=>g.length===2 && g[0].filing_date===g[1].filing_date &&
    g[0].form!==g[1].form);
  const expected=[...pairs.flat(),...q4.filter(x=>holds.has(x.accession)||x.cik==="0001920405"),
    ...q2.filter(x=>x.cik==="0001920405")];
  const coverage=membership(expected,pins.map(([a])=>a+".json.gz"));
  ok(pairs.length===32 && !coverage.outside.length && coverage.missing.join()===missing+".json.gz","sample");
  const byId=new Map(pins.map(x=>[x[0],x]));
  const ledger=expected.map(x=>{
    const a=x.accession,reporter_id="cik:"+x.cik;
    if(a===missing){
      ok(!io.exists(file(a)),"baseline now present");
      return {...x,reporter_id,portfolio:null,count:null,accepted_at:null,reason:"missing_normalized_member"};
    }
    const [,blob,packed,decoded,portfolio,amendment,count]=byId.get(a);
    const b=io.read(file(a));
    ok(io.sha(b)===packed,"packed");
    const raw=io.unpack(b);
    ok(io.sha(raw)===decoded,"decoded");
    const d=JSON.parse(raw);
    ok(d.accession===a && d.cik===x.cik && d.manager_cik===x.cik && d.form===x.form &&
      d.filing_date===x.filing_date && d.source===x.source && !d.accepted_at && d.report_date===portfolio &&
      portfolio<=x.filing_date && d.amendment_type===amendment && d.holdings.length===count &&
      (x.form==="13F-HR"?!amendment:["RESTATEMENT","NEW HOLDINGS"].includes(amendment)),"identity");
    const role=holds.get(a);
    if(role)ok(role.normalized_archive_sha256===packed && role.source_rows===count,"role member");
    const peers=groups[x.cik].filter(y=>y.accession!==a && byId.get(y.accession)?.[4]===portfolio);
    const reason=role?"role_hold":portfolio!==period?(x.cik==="0001920405"?"restatement_baseline_review":"other_portfolio"):
      peers.length?"same_portfolio_clock_hold":"raw_role_clock_review";
    return {...x,reporter_id,blob,packed,decoded,portfolio,count,amendment,accepted_at:null,
      reason,peers:peers.map(y=>y.accession),...screen(io,d)};
  });
  const total=ledger.filter(x=>x.reason==="role_hold").reduce((s,x)=>s+x.signature[0],0);
  const denial=ledger.filter(x=>x.reason!=="raw_role_clock_review").map(x=>x.accession).sort();
  return {revision,domain:"firm",period,sources,rolePin,coverage,ledger,denial,role_screened:total,
    through:"2026-11-20",full_archive:false,admitted:0,approved:false};
}

export function deny(p,views){
  const blocked=new Set(p.denial);
  for(const k of ["source","by_security","by_reporter","export"])
    for(const row of views[k])ok(Array.isArray(row) && typeof row[6]==="string" &&
      /^\d{10}-\d\d-\d{6}$/.test(row[6]) && !blocked.has(row[6]),"whole accession");
}

// The 18 role holds and 34 same-portfolio clock holds happen to have
// identical screened row counts. A total is not evidence of membership.
export function compareSet(p,reason,observed){
  const expected=new Map(p.ledger.filter(x=>x.reason===reason && x.signature).map(x=>[x.accession,x]));
  ok(expected.size>0,"no expected rows");
  for(const x of observed){
    const f=expected.get(x.accession);
    ok(f && f.packed===x.packed && f.reporter_id===x.reporter_id &&
      f.portfolio===x.portfolio && f.signature[0]===x.signature[0] &&
      f.signature[1]===x.signature[1],"filing signature");
    expected.delete(x.accession);
  }
  ok(!expected.size,"incomplete");
}

// Three small original controls. Earlier-portfolio filings on the same
// filing date do not revise these positions. Actual role/clock checks remain.
export function controls(io,p){
  ok(io.sha(JSON.stringify(p)+"\n")==="c71789f5269075a5b4468b4351d0166664e3fd2aecf6ac0ecd2e8f474c767b64","ledger");
  const groups=p.ledger.filter(x=>x.reason==="raw_role_clock_review" && x.count<=16 &&
    x.count===x.signature[0] && x.form==="13F-HR").map(x=>{
      const raw=io.read(file(x.accession));
      ok(io.sha(raw)===x.packed,"control");
      const rows=JSON.parse(io.unpack(raw)).holdings.map((h,i)=>({
        source_row:i+1,security_id:security(h.cusip),reported:h,
        normalized_row_sha256:io.sha(JSON.stringify(h)),first_public:null,
        latest_position_update:null,effective_date:null,trade_date:null
      }));
      const previous=p.ledger.filter(y=>y.reporter_id===x.reporter_id && y.accession!==x.accession);
      ok(previous.length===1 && previous[0].portfolio<period && previous[0].filing_date===x.filing_date &&
        rows.every(r=>r.security_id),"prior portfolio");
      return {filing:x,other_portfolio:previous[0].accession,rows};
    });
  return {revision,period,domain:"firm",groups,approved:false,admitted:0};
}
