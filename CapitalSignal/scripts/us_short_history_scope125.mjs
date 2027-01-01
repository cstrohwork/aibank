// Node 22+ offline. Replay via test_us_short_history_scope125.mjs on the pinned main checkout.
// Rank changed existing companyfacts paths against bd10b4d7 by signed gzip byte delta descending, then CIK.
import {catalog,growth} from "./us_cash_strip_scope121.mjs";
import {visible} from "./us_cash_vintage_scope122.mjs";
import {correct} from "./us_lineage_scope123.mjs";
import {bridge,calculate as baseline} from "./us_cash_scope124.mjs";
export {visible,bridge,baseline};
const revision="e067de5281f094c74c9e72b628dcc16900a7a3b7",version="cs227.us.cash.125.1",vintage="2026-12-23";
const scope={start:722,end:785,revisit:[661,675,701],denominator:1872,previous:"bd10b4d7f3c49802578bc91b79818fafb7e97119",
  baseline:"b5457adbec3a48f4549bc3f2c39a6ebd20a67135",current:"fc12aa5c610192395cdedbc364d8cda94f6427a1",
  projection:"901e669be19f11fae4cf697639ca95f5a80cb7d5"};
const files=[
  "0000910638-c975bea98aa901a9c721b30830a23c896a3ce9d2cc74ee2fb196a885263d8899.json",
  "0000911177-57997af66d88d3694843dbc15777382937a262023154a2abc9cb5a11b85d75b3.json",
  "0000912093-d29011d342bc4615bab01737d95a5189e13649dcee8e4c271a402e6aefec154c.json",
  "0000912593-7db7825f67320fb3d2340d0aadd0de2d7b573a370563a9f02e946cd0348caea4.json",
  "0000912595-6f21b4d4255316bb1d44fcb5ffbb80f17c60725cbc2a1eb672e1d24961176a4a.json",
  "0000912615-9ac8731bd7d698d5ff1e732331863b220d515f00a354373d9815ec20d682bdce.json",
  "0000912767-5caaf155eec8fd2ee43314bceb49161a0a078981fe13a41d38b4b36ff0caa9d9.json",
  "0000912958-0145409a36563771a961bb2c6c80f197ecf96ea4b6417787a2bcd4b656a26d2c.json",
  "0000913144-180f7683b4313a9f155aa37c6f4ea0c8a66f7809633222aec8ab21263ef636d9.json",
  "0000913241-713676bc595b4a0956854e262015dc38f9e0caba9e32faa62d008342eed96fea.json",
  "0000913277-0e8914081ec5f93eeb9c3c944517710e72834dcd21b693b85c4b644c93460095.json",
  "0000913760-72a4dad49be9cdf93765b74244e066292681db24f71838af6aad082bbd39df91.json",
  "0000914208-198fc5b165e8f9cfa504a49f95abfcab31eda676e31c984ef017fa64b58a8abb.json",
  "0000915913-c28ce5c7431cb1ebb7869ee962011fef08251b18530ba8da8753024557fac6d2.json",
  "0000916076-42ec1dfa29a9d1e96a18edd2093902c06ab27c342139d07e11a3a283850cb7b0.json",
  "0000916365-7b79bc21262ea938e1a59d4a161ba37f452421c721c1706ec3300c12e00c866f.json",
  "0000917273-14f5d0aea80a65c8b73aed95dbe92393adf9112de6ac71eddcc8f2c86efdfc54.json",
  "0000919012-1e87ae107b7f0b1f96436c05e7d970884d06e4adc8992122ae1dc2bc2e5717f4.json",
  "0000920148-c9f0ea1317cd670197cbb9b0406a67a612c526a9a383ff96d7a0ae1f281af053.json",
  "0000920371-ccc0d107339730cf7cce52d89c1ed886b1ef4e31b2c42023f7fd122ad553bd85.json",
  "0000920427-5875b3f14bf63e8f0652cdb57472ce40e60e2e95b0a14185f29185e9e6a568a0.json",
  "0000920522-31b4de130249aadf49b9145c82a64dbb342fa7056abf220163cfb697d4a7ebe2.json",
  "0000921082-bed85b60550950a3565c823e8bd11effa93071cc302017b56418d09fc699da66.json",
  "0000921582-5e81580cdb61e7cfb476115c36bcf895c73d2a83e18a5c7ac74c81862c192cba.json",
  "0000922621-ee8c22760db88f2f4eecfb2a15e20e740ebf3b26a7ba51834c2485a47b83c4be.json",
  "0000923120-48a9efe079c18632147b7d70a305081c6c65a2a7f06af506c2fd63ee94ce6a45.json",
  "0000923796-8614f5734fdd2c9dcc8ea981de9371badb07a61817aa7add42cd3aa8904cbd73.json",
  "0000925528-1594e2e098596c4dbd017f45504743c13685f9eb7b813f96830d7027f405bb9f.json",
  "0000927003-9a441072c932e3400ff986a9cc2b05df1ed6761dee231638ad8a7acd9bfd03c0.json",
  "0000927066-08ffa616f08db018bf2160012b6f2f37fffaae26ba36f50d969c75fb09125f32.json",
  "0000927628-6588664b96514435988a994df05857313d8b8d85ceb2be923dab191c81e45090.json",
  "0000928340-a36f8a9ad023dc15b3289d4dc048a36e06d2b0f43d78858e6e3b2b467f86dde5.json",
  "0000928658-30b893cb772e34349fdcf7491011a7dbbc09d3f33af783177923cda55f2a7240.json",
  "0000929351-ede36df9f7b260784b509a1cfc425aa2e30dc98878ce5af6deda0104fc850cda.json",
  "0000930420-aa785ce6a209ed3bea0dc3ae54c82469ef6bed19ae1b15a33eddea011b37c073.json",
  "0000933036-3c8b415adc612dd271956ccdb5f1fb8988be5fb26f18dd55aa2e22e6beaa8cda.json",
  "0000934549-e4347d53b4566f42adf95f0c98cc243498780d0598b009394b3106e64e4de8c5.json",
  "0000935036-b6d391c8b0e8edef5243fa4f3286ecb19cf7dfc512b77a6f558d20ff0158edc0.json",
  "0000935703-f770dc8d03e53ed09e2e0a07ee0c53a4e2b5c8dd582750566fb55bcba5047534.json",
  "0000937098-0eb47a61625e05fd085666e1a42a0b7cd6819c6b1572ba23ed151dc9538e8ad0.json",
  "0000939767-126ebb2bd700c98c9155071b02613e36097d460ad57bc8b0e1b3698c30efe4f0.json",
  "0000940942-da7075f04778e74bc1645111981961fa8ba72503f1529b7abe13f4084c3859e5.json",
  "0000943819-96e6a4747f8d8b0ff2030d1ec1e4cc8badaf550a4e587ecdaefc60147c694293.json",
  "0000944809-812afae92063d2639d1b45ba55eda4ad4c645e07ca322bb618baca776d1010ca.json",
  "0000945114-bc649bfaaed0210d6b472b62e4f2593dd7f783e96d17a827441f0835e1ae5887.json",
  "0000945841-3912bbd24fd283b1a0f31360bde65f6f5d03d837f9e428be96d698430cc82aa2.json",
  "0000947484-4b049ea34b587087e90d00855adcba8708d7568b77c5ca477e617bcac5dc96b0.json",
  "0000949157-61a4dc0de99eb15e4584839ce67d85d1602c8cbfb7bd789af63c7c2f8b53025a.json",
  "0001000694-15e21236ffa2735ec82dc3e55ab2e91e53a3a6106b08a6f878e2078ae95f3b56.json",
  "0001000697-0695601a6b3dd1b68dbf219ab94027ee6fd3ac96e6019653105f8215ba3e29fd.json",
  "0001001316-7a0fd7a6371ab014d753f9505577b845902168d5bcf368bc2cddc0889b04d97f.json",
  "0001001614-60728ffe72c17de0cc8227782dbb87d070ed1e559956640ebbc1b73bb91d3f06.json",
  "0001002910-12e157275fb33952052b89b467bfbe65d260e0e775714faffa7d38b7d277ce70.json",
  "0001005229-d4f42a864a899224e04ca3896c71bc8619cfe02980d55fc4b7135e5d7724a574.json",
  "0001005731-27c87eac0ddfc7720e5470d50191280def332a4b42fb569ba0c64a109c5e6bb7.json",
  "0001005817-cb6823146d772fe214c8b8840c2d640b2334b4b4e9dd4ff706c0ba0850f51e46.json",
  "0001009829-57866d46e72d2a012aa683d18f3bb6016d0ba7a70f548a8a5c7c743090ad38be.json",
  "0001013857-8fdfda2583f84b99732705c5042ff37d4b613908643371bee4ed2086affd96bb.json",
  "0001014739-a87b4d247ccdbe42464937c01ea739fdfd92894f6b17152778010ff48b4c95de.json",
  "0001015328-6dc867ef9465ec132d64be76d78a8dba73e1a40fd303dfa09dddf4d4db385f90.json",
  "0001015383-ec07950bb2bd422f1d81db2aa79edb3f3887ad7bd262fea8b2d94f6206719aa4.json",
  "0001018963-320622b179d7420afdd49c64930b0590066f94fd423215844ad105c1757d1159.json",
  "0001020859-cce771f27257aa61e900713202def52c9e46e553213b036b9e0d6ee4f45ef8aa.json",
  "0001021635-d61a1772269f28bfaa8417acec137792c37bd64649628051da29dc36be7b0b4d.json",
  "0000849395-264e60987c7bab33bac2f8074612a1be87d1b38a2bb914c0121ff5914165c664.json",
  "0000866291-48598c2e1155f30cc2203f40d4b0087761d2ac1e8931b86a2ee9aef5e54c1605.json",
  "0000890541-44cfd7d3bccb4aac2f5d7bd4044e2ce14474c3ca9ec9acb68bb4aebcbfbb6896.json"
];
const facts=[
  ["0000910638","0ba4c2e590b89ae3b756a2249f2a518ab78d5be8","86ecd034b8ec0ad00152eb61dfdea516fa05f3844c6e27be93e391f5b94a5cb9","0461c460e23ac94a8ca6b370e3869ae4c555115da0910f94c079c2dc071287c0"],
  ["0000911177","06cb8323cd4a146f30edb1550474c41055d50234","8b55e1864d4864e2a48bc043478806b22a95884aaebcb4694046931809b52653","3619be5e0f20eacd9681b2cc7db910ac887f7f01e1d95e8383c845126e31f36e"],
  ["0000912093","f5e1d7a7582c4cf05d1124a13c05b39a7fd22fdd","a4ddf0734878eb38f5939d18603c07b62c4823bd8e3c8f3edbe0b1d09ea922f4","30372b44991494c5fad5bc733f003b22b3ff546ed8e432cea366113037b333bd"],
  ["0000912593","08b7bedb06975e3db79a25095d44e3620bb8a66a","dd0750de2b2b4b2d953a8346025d5777e1eafe81b76af1a601e589962ac3e75d","68b296d6d4554cba9739eb47fd642d46716a3442ced0a0dc5f00ab8a18eece26"],
  ["0000912595","6ca7ba8ab83a799fed1f3d897c0c7776c01c4a15","b23502567e9173eadb11f62c72da6228e0e4f668675afeadeb7601bd59e8513a","4df919a5d97bd03ecdc49635b8a43a796bf0268d5a3159115d3ddf13500fc281"],
  ["0000912615","4515882997c7dfa33c9944210007959617254c4d","1aa0fa703daef6c36f63999e999499304e00fe06183bb70f33a2ee521ffbcd81","c8ff98bdab220ed5a322f37f6a5e5e54efdb597b2c7828c002fc9a87c5af2d32"],
  ["0000912767","cb762cc772c128361bedb52e751f580d116b7087","6fd496f8f1772518bb9e2b89017fa0caf594007ab88a0a2d16ca538e45a1f717","9d28bfeae8efbf1c20f8958f728a8c995672a1adcb7875497af8ca1938fd5b34"],
  ["0000912958","48b5743d125cfa6c0bed8b431812aea6291bab22","be805a21d20a5fdbd3f0b5418e6ed9a65b5b1d83c5e217b26f2527de2ba482a4","e940067f2a0fc9701c7753ab9d34f4af6783764284de17330e2b53cc15bfddd7"],
  ["0000913144","0f44bfe187868ced111b67f879bebcaa5159a72e","48f4f0bb13e69837ff464a217e1b916b48d341eea3f2e93d8ea49be983943016","5c059fd8abd02a2b8764b48cfb65cab70697e9b6ca61b83ef01c250384139360"],
  ["0000913241","414f9f511584d3d483dfd153ed56e2053a42fa12","8836d114e256866293bb6e799feb1df93abdbd366d0eeaa01b3cd62aba450ad7","251b382f0a1be7076f8f0be264aae46d575a6b99c32f5d6d2af3f5fc024d2e67"],
  ["0000913277","2a6fa0e7c71724bcda3f2c8ad0dd0046cb67cacc","68fc737a8648a5bd097e61d1388acfc8427e729dd5e0ce283332460d259a3efd","a21f677318423d650050edd76bb10249aba55fc324c2bbc27c64e26798bf0786"],
  ["0000913760","290b9965bcd3b23ca9f914beea3593597d1b9d8b","dd382fc0062b081a7fc38b72eba5a51e1207764fa26fb132ba5e8525b8eead6a","6ef8ddfac419edb4f41a102a088c1827346d1b79f4ba17279c98ffa9495d4019"],
  ["0000914208","da567937a5fb9066fbdd395695576ae48e61951b","959d2a7a8f1d5cb583055cdab66a14a3a67b601fa8808a42a268b7b64e2d0b7b","0a832db210fc463a95c9fdf4ae8fce3805cc74273827259cb5690463377c66d0"],
  ["0000915913","e5c1648a036f94ae06af078a56dd4f964b4a40a6","6c6f42cd5afb07beadfa319ec262b34a7ece941d59339ca58ce9c8f10cc2e0c0","17ec1475cd3ce44c9c578deca3644ccfedea61fa9bae34547f6b9affa341c90c"],
  ["0000916076","2f2e677228c65c8c1010df29357e2a0f33e03496","9838d2017d1d80a87747487233d5bdc1f7bad84dd9bd3b521dd4dbb64bbb2e44","7da9c1fe39de07673b7f950bf4f683bd419630206babb4d37c9885d6789cccd7"],
  ["0000916365","cc9b9d9acc4dea09a6cea30b8a14f9ff16d25a8a","789e6ee49bf1befa29eaa5e72edded752ff8c0f5e6e79379032631a03f9ac404","def2cadf7803fe3cca93f9dd55efe3ba53d2b0a77838f84c754e9be2aad23388"],
  ["0000917273","63f42c115baf64321489ad5982fd38247d149c62","08f10f971961fea2110ea2278c14a296309085cce14d1bc947bb65b3abc07ee6","1d5db7c61eca4a23810a26b9213b1655c42cae2fe0e2798aee49b53e6875210e"],
  ["0000919012","da56edf26a085c9902b3601389f480f20c3fb9d4","459ab7cf8f3eab9834ffd7e227698e45ab8e90c4772fccf4e7b29f433812024c","8ef7b01e5db2d1e91974bbad481a0dc7e9e519833223ea34e016a25d538824fc"],
  ["0000920148","bb025435f9f3c7f69ac32e75ea7567244bcdbd68","bccba23a7f98b8c05f8ca8beafbb59c304add26b161d7d759ef91b9f5b444aeb","2bcba3f665e63d26d50da9080e91e6292706e05e3e712baa55a2aac628481e75"],
  ["0000920371","8500b2b013318ecf546888575074fcac2afddd87","ac043436fe2f74d8c716e2fd1e29a3e50fc207fb4e5393ed45f96e458b1fb04e","8feb8d10a4cb6045ca6f0b864a86ba4f210d3eac32be19cf58aff2848ff377a9"],
  ["0000920427","426239e6c492b6e0401849b53813c9685f585506","22fc509869984154264396edf1ca6c34cf42bcf8260e3695a40ceff022988f2a","506014122f6ef4d65be52d4a9fa8c9f098dbae782fea236eb626b0a291511c45"],
  ["0000920522","96fbcf9262d4931df7b6612fc3725d8ee59a98f2","656cf4bc1257840537501843bb08b3aeac7f982b2479c93d569ca5b986db1809","242d45527f6f95e72ba51e14e95befb4f414c81e9e3c98b74c2adbc7c9e1a62b"],
  ["0000921082","125a2bdfd479880e0aa08cc668e4cc649cf1fc45","64b72d6c21b454ba76acb406b43cfdebe294d40fda83de675b2c202fe83b6a46","2a85fa5df5ac375066c3806fdf71276fe94499f9771c2ccb9f43a512cb26f93b"],
  ["0000921582","b1ddecf159a094aec70fb136bdcf61bcbcc38b54","8faa5480be430f1ed465921c1a167a0e3261266b094e1584b57ddd03a000019e","8fa6c52b37765b06554c95d77205418f00a235b88b951dace1b2f8e591cb0890"],
  ["0000922621","1e76dd106b71ef774412b65d393d1c297a3e6587","1f86ea5d3f4e3086afc5a73a882f7d1c2d82dfaa596e0a788fbd7a651334596d","e20338254f6da236df6ca20925bc7f7a149f2d21d7fd239043a110fecad1903a"],
  ["0000923120","772f57db5196a44f2e5cb2a67f54bcf32a41034b","1d261bdfd1c39baa113f87c80aa7e66875221cd0f18cc3ec4ff506cc0ff9be85","825c2e73791db6949046f7baca4b58a46e39eae6e4656d0a2aadcde25e0cb1ed"],
  ["0000923796","1e6eca8443bf3bf268ff1fb749f040c6631da0fe","da954afdea76b05bc3af6a49f4f728f124d1bf10c56c471d432ec58b03fecfe8","1bcda690edbcc4505441f1eea50d936d948204263b954de170ce04fb9f1344b6"],
  ["0000925528","42cb945e952afac8ba7ce581ea09b960d85659d6","189cb087cc0f620b03ccb0b55b26aeed79eb5ee1e69e9b5d53e1324fb5ca55a8","a3e8efa8bc66fea3d11d360129f246d97091edf6fa0f0a025b8b152b83479e05"],
  ["0000927003","40a71678de818234bd865af380458c98d64d57e6","19bee63cb0c12442e3ce0f95438a8ecd86eef83ac7646325dc4737050c4862ba","40521bc7b062a9ce21aad42bd729ad4923e6f5eb1fadaa6d844822fe85c5d4dc"],
  ["0000927066","ed8529a87f817c9d9aa75fd15a76da7f7e113383","886e42ec1db72e20683e2cdc355687b83aad8fc2c817d2850ae72249d630ac0b","a65e003291c37263129fbd212a44ca95104e9802862a531c0dc0a1371b6d59bb"],
  ["0000927628","451ceea4ab8a791906a26338456ba029bec5acb4","d4c191632b467131f72084143dcdd1ba5911c874504f82792213a4d158637359","f74bc08c642bc8c9f850e9c8ca18501c7d8b935e74d5e4cd7bd013f544d0f2ec"],
  ["0000928340","e5a7b7769a192c5b6361e083a5eaa34d09dc8bf2","9702eeba1e47f5e2f23f5a3efc39f183f26905b5260258becdde07d0451d4b60","eef3ad83a9958a772f21d60f7592b23f02e83321e33fd7a4df2258fb5a5b8073"],
  ["0000928658","ee0278d59a0d1b3e343cb1b0f786a88a9b2fd360","447d0d7a69e93a0b9503c9461567054350443de0c6480e7cac98ce24d625fe6e","645a1f0ad53f7d99a3f8ac8fcc964da4629b218268cd560ae703bed1cd949e20"],
  ["0000929351","4fb27ed9b47afb923380dad045b992129bfa3835","f9605e22f6ce58c0ebec69d1efc4071bf7cb07c7c69f91c45f7446ac86132584","b4cdb10fdefb47df4d2acedf29bcaca129f1309af856c82d459b5d3d5a04480a"],
  ["0000930420","c0831b843b6f86b4ac27fa43037a3ea0d2f668ba","82ba3eebf838b0542b9d60b2291510dea3d37ec57488a0b0cbcb842bd0f4798d","f3d6b8b58181aa652ebd5f3196f463bba9a9e30eb9adada388de8b57aa301328"],
  ["0000933036","1b2485d5ad543760bc9895fdaadbd982d825ba26","2b75579481cab6717ecd0677cc721fd77a7e8863092471333d5f0d4a364f16c3","0ad60311273f60281008b0cc7bdadeec0308333e15a07433d2ed9bce91915425"],
  ["0000934549","d51680afd5938aaa9310992e0ba6351fe4c399ea","b3507a932e8dfa4a92567882585826e714b9e6e1136e83294c8f7c0b74cdabb2","570391d52d9d2f462925d1b348fbc806ea323feea2581d2ed9e9eae976970b04"],
  ["0000935036","3d50829df40c458ba8880ae0f4cee4f98df5366f","2800c8c68df26e412829c2ba6520a8e11059c5bccaa187a4d16e391e57fe7863","d223be6320a2a7bfea188254e812dcb889e16145f2136688c375cb2969a66626"],
  ["0000935703","4bf4b6e2ce3f8004bd071b2003dbdb0cb4bfa408","5ef2e2336da2cf88684cf68c6c09819ee174dd3ba80c2691f774821b994835a9","1b43cb0f7be3b52bbe79555afb7d430706f84bc5b078147f29fbaacd8409e58e"],
  ["0000937098","f38c24882617035a9aad2b00d2bdc477bcc67097","411ed2286a7d826317497a3bfa1c9cc5bcbee49a82326eac41a0ab9295c2ab63","b2acac5ee7a258a70621e357b84148c2bfbf4a4c7c579fe39bad27b15f42046c"],
  ["0000939767","da830ee84ad1fe381281a1a23be54dfef49e16ad","539b7a8219e639e45d669ebe09bf7a846b093c49a7f70364265cb59ba40f5683","ef3a72ae79f2cecdc374abed24b596c8817d78a217000cdff62f8242cc228477"],
  ["0000940942","450c4a83876321c96cd9102ea34bc980e95742ac","d4c397d026050ef8a6153f9838653cee48a19a731a04844c22431e575767e537","3cce668fd19d3ad50020128ce609258fbf37d4ead2bdde685e97307875b7a47b"],
  ["0000943819","38e93fe3d54fc69fe2c32706c1b6856e8c4b9002","4b89eeada8b433a55ce59d1709aedb6afc190868f972a8f47699d96ba54fa4cf","c51501665451be1f6aa098fba059a9c7104fbbda8554cdcf19754b6b8116baf1"],
  ["0000944809","46db079e0d15f916158508460aabb08d0b3b2aec","552af25ef2ecc62090d10ecfa85f9f4d1bda19c929afc90ee96e3bcfa04f0e70","84c706ec91327bb5d988c8de379a5bd34203b1167ba78ff31ecd32c299ffa06c"],
  ["0000945114","190001c8de52b9503d52a96f87371f5990c14803","8eae807d6774e2227f15e875370dd1b0a9cbb18722bc3c5c5647f5214f583030","fbc13c50b42bb42d61a490b02ffeaf586dbe97644485662602710e339ea24e9e"],
  ["0000945841","8cb11f30ad3e3c229b329ab2b9e688e5207a4cbd","4b2eddfd9feaeb498ef97ce08f8d690d8b1882bc51bc145c99bfb375895e87b2","978daaed0bae7b398af9b2b2b8ad2357766acdb5986c189e2430e937cbe326b8"],
  ["0000947484","74555fdbffb947b0d751ad5664867395be840081","f198b79cdbe84f751f18f52895bb1e7876d1429b921c5a32b62204f137f4fb13","3637e151616ac7ad5c843e09a844281c0770c25254863bfb7f49c1a256336fd5"],
  ["0000949157","18b49fe55c6cb7bc2334829cbf451c952fc96fbc","f6b90b98e17aee268a2373214fa6f316693672441f9277492164375c7057a23f","8db78a0a4458aef2fce71276e320a3e8a70c6c927eb90ec5e2d85d9d3ff78daa"],
  ["0001000694","3187bb07c4b4a2e187fc4cb2bb23e943cdc1cfad","79b47d38b35bbe8f7f3ed5f467510ba1b2b61efdd6ac544c70492bc973cef5cd","e44c8a804736d1ed35fe13df5cb35504ccca70e58eee6ff521a90261e8fb0d30"],
  ["0001000697","80fa478212506b24d7d437a257fdbe8ff1cd4d79","0216872983440c1afa29a0e4649d3ba9f71b3eeab683b5b982e6a17977ea70ba","034658b64ec4121e940d9cfbdf0dda7ca09e6fa1046d71e4423a5ddb4c92d82f"],
  ["0001001316","b5de24ac6edaecee8a23c4186f640d4abf8cbbba","ae5ff75ea377a396588b1ecc590a08f5d68eec2afd21d5fe3c26c8f9bbd89a5f","8013c83e4072b0bff8df681dbfc26cd46382dd932e4972da89526ecb2e3e9f9c"],
  ["0001001614","c855d32bd3ab3a582a87235b3c761b6817ef4845","3ffcb31345203fb0c4d9169ad9cb8b4173afcc8bfcaaaed6cb1f5d5cfb854d70","7532908f3c02aa882491c33ca033a17f8641c638137a3e5b8c3e0870fe9e6275"],
  ["0001002910","c12216e44dafc3c0489ec503efb67664c57b7d59","312ac7682d977e44929aa11bd9563aff14b5049de562fa0da90de990951ba2b0","d93358eefb2b2771a676f7f4e737c16850570898c628349ee4671160ae35c37e"],
  ["0001005229","e3e36e4c3a95b28e8c0a7d8e34894aac3f869839","2641c0a0ac83cfbcc46ad583a46b951a96a657958ae54618f1a6fa12f2cc1eea","0c96d7a0050ea836f1a23eebf91ea648beceae415518d52f3a9cd237532cb138"],
  ["0001005731","ab0c365eba1f810b8ed4e77ee2a3d6230ddab739","79b183c734b77234be836231ee96a6e7748eed1d1d31b55bac0fb9e7f9005449","9784102487f184329b2ca63b3df95c04b9d59b9d79173af6df81d9ee3752cb80"],
  ["0001005817","e8a802525bd4f5e467c3fb9f8b3bca5b66691753","d6bad87ca03ac39379cdd4397e76fc3234783f2b64dfca798971b5c16eedb7c0","05f052fb44700339f559325152cec903aa6baf5ba8f4732bda6d794bd61b2b37"],
  ["0001009829","a27a137583a980b4cb3ee296f0d6537eb8d54174","ec0c882af25ca7acd44ea9eab5b467302b572f7a6419f86dffcce95dc2ce8d41","9a30de3f655325b9e4273390b170915c1e180ae6c6f0e5fab26a6d8cf623a4ff"],
  ["0001013857","3089314027ea558b1581394cf48dc62dad846dcf","66213904c624b1608112807bab07f8cc7d01aaf37f0b35cda4b9de1b3029bf44","e7a2fab01b61c05bd29947073ea4e358580cc7220404982a17ea9c31c96138ee"],
  ["0001014739","f7a1406b4ce0324380fcdc75a5f28e362c039887","0547fd0e7cb237e64af46527f9f5efdcf1eff20012b89ae37f9f1b11a4f4ac32","15a1fd52eb081f581f76d3641c477e46b65107a26023523e3d9269d5e599203c"],
  ["0001015328","69f41cf76ea90b3bd0ebfa188bcf51b1cee5d701","5edf0366ef1785c08aa210c2f61887abdebdce89d3b3a1894293c8c1060fcbcb","ab649b996715b4cb6eccd2f11915f863af93144b4285e149246b53bfc5ce1b0a"],
  ["0001015383","ac0ea746a7deeb55eb4e2ac1ea2b045e539bb715","fb778aa23f0f5712652c15ad16a42d94e7f53a7b81181f1e0d232556fb6a2bc2","f47c60e8853b0852e79834bb04ae7e6a00b0a76070d63ceb797e6e1bed5dc31c"],
  ["0001018963","c5866d28ae3b6c2215f463a47f8e48ca6cef1c2d","8a9de43a4092894567b455207811d5fb46f4d3b4873a55479523f0f7927ce916","0955df355a38cdd8e3441868412df8a13e914cd2b255b2c06a94428faba4513a"],
  ["0001020859","07a43405d4ba5aa4d19a13b4a7d4ff12b7df2bb2","eed8dc5aacb98ac258bb5dc560b9e4f214d0b476fffe3bf728b51403670aa665","9ddb48d1c0da714fa8fa4ac84b9985baa7e9e98328d83eb4a73102b4810b0fe2"],
  ["0001021635","4af1ca55e903aa1927ee8d3c32fc971201c2ad1a","9c1fe432b90e3bf832acee7d16d0d5716ca8f8a819a337ecc77842f5a4652dd7","501fa58716b49fa531b7279317f4e3be5d764275256b68942e3fd1285699d8ba"],
  ["0000849395","0e3c04c1be5b1fa525c31a927bf22a5a69c9bcfa","58a6c90f0d9e99981286b55ed46269f8c9cd035d361adc56a6fd363bf39342f3","aafd6630a639eaabc7657d50eef9498c7b379c014be1f450a0a4d2df6a2c02e9"],
  ["0000866291","1e59535180fcdf3069268af6126c8c69e9b759c4","1f1a92185d0bffab1f0099e7eba4c130292aeabfdfa8c46008cd34a23f4b3242","4bdd88dfabcd842a5e128ea61ce705899f32b3ddaf2b35ceadc874dcf53599d2"],
  ["0000890541","acce70db872e6255642d197321abba101e7d4bce","f2c2bc4fc43f063814fac07db5101ebea5ab358061d7baa154efdba84785996e","9133ab0e0211a2f7afb265f74f75d5e3c8ef3a81a460f2d826dc1dc02940ee41"]
];
const ok=(x,why)=>{if(!x) throw Error(why);};
function date(s) {
  if(typeof s!=="string" || !/^\d{4}-\d\d-\d\d$/.test(s)) return false;
  const t=Date.parse(s);
  return Number.isFinite(t) && new Date(t).toISOString().slice(0,10)===s;
}

const day=x=>Date.parse(x)/86400000;
const oc="operating_cash_flow", cap="capital_expenditure", fcf="free_cash_flow", margin="fcf_margin";
const tags={[oc]:"NetCashProvidedByUsedInOperatingActivities",[cap]:"PaymentsToAcquirePropertyPlantAndEquipment",
  revenue:"RevenueFromContractWithCustomerExcludingAssessedTax"};
const length=x=>day(x.end)-day(x.start)+1;
const fail=(reason,ids=[])=>({reason,ids,value:null});
// Scope121 arithmetic adapted for partial histories. No padding or fabricated fiscal windows.
function issuer(d,cache) {
  const formula=version;
  ok(cache.cik===d.issuer.cik && cache.source_url===d.issuer.companyfacts_url && d.as_of===vintage,"issuer");
  const byConcept=new Map();
  for(const [metric,list] of Object.entries(cache.fields)) for(const [i,r] of list.entries()) {
    if(!visible(r)) continue;
    const k=JSON.stringify([r.taxonomy,r.tag,r.unit,r.start,r.end]);
    if(!byConcept.has(k)) byConcept.set(k,[]);
    byConcept.get(k).push({...r,metric,ordinal:i+1});
  }
  const cik=d.issuer.cik, evidence={}, windows={}, metrics=[];
  const a=d.views.annual.statement_history, q=d.views.quarterly.statement_history;
  for(const h of [a,q]) ok(h.periods.length>0 && h.periods.length<=8 && h.periods.every((s,i)=>date(s) && s<=vintage
    && (!i || s<h.periods[i-1])),"period order");
  function read(kind,i,name) {
    const fy=kind==="fy", h=fy?a:q, end=h.periods[i];
    if(i>=h.periods.length)return fail(fy?"insufficient_fy_history":"insufficient_quarter_history");
    const cell=h.statements[name==="revenue"?"income_statement":"cash_flow"][name]?.[i];
    if(!cell) return fail("missing_"+name);
    const [value,unit,start,method,index]=cell, ids=index.map(j=>kind+"/"+j);
    const refs=index.map((j,k)=>{
      const s=h.sources[j];
      ok(s?.length===10,"source index");
      const [accession,filed,form,taxonomy,tag,start_date,end_date,amount,u,source_url_override]=s;
      const matches=byConcept.get(JSON.stringify([taxonomy,tag,u,start_date,end_date]))||[];
      const exact=matches.filter(r=>r.accn===accession && r.form===form && r.filed===filed && r.val===amount);
      const fact=exact.length===1?exact[0]:null;
      const rivals=matches.filter(r=>r.filed>=filed && r.val!==amount && /^(10-Q|10-K)(\/A)?$/.test(r.form));
      const conflict=!!rivals.length;
      const revenueRivals=[];
      if(name==="revenue") for(const [j,r] of (cache.fields.revenue||[]).entries()) {
        if(!visible(r)) continue;
        if(r.start===start_date && r.end===end_date && r.unit===u && r.val!==amount && r.tag!==tag)
          revenueRivals.push({...r,metric:"revenue",ordinal:j+1});
      }
      evidence[ids[k]]={cik,cache_metric:fact?.metric??null,cache_ordinal:fact?.ordinal??null,
        cache_frame:fact?.frame??null,conflict,rivals,revenueRivals,accession,filed,form,taxonomy,tag,start_date,end_date,value:amount,unit:u,source_url_override,
        source_url:source_url_override??d.issuer.companyfacts_url};
      return s;
    });
    const veto=why=>fail(why,ids);
    if(unit!=="USD" || refs.some(s=>s[8]!==unit || s[3]!=="us-gaap" || s[4]!==tags[name])) return veto("scope_or_unit");
    if(refs.some(s=>!["10-Q","10-K","10-K/A","10-Q/A"].includes(s[2]))) return veto("non_statement_form");
    if(ids.some(id=>evidence[id].cache_metric!==name)) return veto("source_unmatched");
    if(ids.some(id=>evidence[id].conflict)) return veto("comparative_vintage_conflict");
    if(ids.some(id=>evidence[id].revenueRivals.length)) return veto("revenue_scope_conflict");
    if(!Number.isSafeInteger(value) || refs.some(s=>!Number.isSafeInteger(s[7]))) return veto("precision_review");
    if(refs.some(s=>!/^\d{10}-\d\d-\d{6}$/.test(s[0]) || !(day(s[5])<=day(s[6]) &&
       day(s[6])<=day(s[1]) && day(s[1])<=day(vintage)))) return veto("chronology");
    const [top,prior]=refs, diff=method==="cumulative_difference";
    if((fy && method!=="reported") || (!fy && !diff && !["reported_discrete","reported"].includes(method))
       || refs.length!==(diff?2:1)) return veto("method");
    const annual=top[2]==="10-K";
    if((!annual && top[2]!=="10-Q") || fy && !annual || !fy && annual && !diff) return veto("filing_form");
    if(top[6]!==end || (diff ? prior[2]!=="10-Q" || prior[5]!==top[5] || prior[1]>top[1]
       || day(start)!==day(prior[6])+1 : top[5]!==start)) return veto("boundary");
    if(value!==top[7]-(diff?prior[7]:0)) return veto("arithmetic");
    const days=day(end)-day(start)+1, span=day(end)-day(top[5])+1;
    if(annual && (span<364||span>366)) return veto(span===371?"53_week_base":"irregular_fy");
    if(!fy && (days<84 || days>98 || !annual && diff && !(span>=174 && span<=190 || span>=264 && span<=281)))
      return veto("irregular_quarter");
    if(name===cap && (value<0 || refs.some(s=>s[7]<0))) return veto("negative_capex");
    if(!fy && annual) {
      const j=a.periods.indexOf(end);
      if(j<0) return veto("missing_fy_anchor");
      const anchor=read("fy",j,name);
      ids.push(...anchor.ids);
      if(anchor.reason || anchor.value!==top[7] || anchor.start!==top[5] || anchor.top[0]!==top[0])
        return veto("fy_anchor_conflict");
    }
    return {value,start,end,ids,top,prior};
  }
  function strip(i,name) {
    const pts=Array.from({length:4},(_,j)=>read("q",i+j,name));
    const ids=pts.flatMap(x=>x.ids), veto=r=>fail(r,ids);
    const bad=pts.find(p=>p.reason);
    if(bad) return veto(bad.reason);
    if(pts.filter(p=>p.top[2]==="10-K").length!==1) return veto("fy_count");
    for(let j=0;j<3;j++) {
      const x=pts[j],y=pts[j+1];
      if(day(x.start)!==day(y.end)+1) return veto("noncontiguous");
      if(!x.prior && y.top[2]!=="10-K" && y.prior) return veto("mixed_quarter_methods");
      if(x.prior && [0,1,2,3,4,5,6,7,8].some(k=>x.prior[k]!==y.top[k])) {
        // Some filings report three stand-alone quarters and a separate nine-month total.
        const three=pts.slice(j+1);
        if(x.top[2]!=="10-K" || three.length!==3 || three.some(p=>p.prior)
          || three[2].start!==x.prior[5] || y.end!==x.prior[6] || y.top[0]!==x.prior[0]
          || three.reduce((n,p)=>n+p.value,0)!==x.prior[7]) return veto("vintage_conflict");
      }
    }
    const point={start:pts[3].start,end:pts[0].end,ids,value:pts.reduce((n,p)=>n+p.value,0)};
    if(!Number.isSafeInteger(point.value)) return veto("precision_review");
    if(length(point)<364 || length(point)>366) return veto("irregular_ttm");
    return point;
  }
  function level(k,name) {
    const [kind,num]=k.split("/"),i=Number(num);
    if(name===oc || name===cap) return kind==="ttm"?strip(i,name):read(kind,i,name);
    const parts=[level(k,oc),level(k,cap)];
    if(name===margin) parts.push(read(kind,i,"revenue"));
    const ids=parts.flatMap(x=>x.ids), veto=r=>fail(r,ids), bad=parts.find(p=>p.reason);
    if(bad) return veto(bad.reason);
    const [cash,spend,sales]=parts;
    if(parts.some(p=>p.start!==cash.start || p.end!==cash.end)) return veto("unaligned");
    const access=p=>[...new Set(p.ids.map(id=>evidence[id].accession))].sort().join();
    if(access(cash)!==access(spend) || sales && sales.top[0]!==cash.top[0]) return veto("filing_mismatch");
    const free=cash.value-spend.value;
    if(!Number.isSafeInteger(free)) return veto("precision_review");
    if(sales && sales.value<=0) return veto("nonpositive_revenue");
    return {value:sales?free/sales.value:free,ids,start:cash.start,end:cash.end};
  }
  function emit(name,kind,calc,n=0) {
    const annual=kind==="annual",trail=kind==="ttm",h=annual?a:q;
    const indices=annual?Array.from({length:n+1},(_,i)=>i):n?[0,n]:[0];
    const keys=indices.map(i=>(annual?"fy":trail?"ttm":"q")+"/"+i);
    const points=keys.map(k=>level(k,name)), x=points[0], y=points.at(-1);
    const needed=indices.at(-1)+(trail?4:1);
    let reason=h.periods.length<needed?(annual?"insufficient_fy_history":"insufficient_quarter_history"):
      points.find(p=>p.reason)?.reason||null, value=x.value;
    if(n && !reason) {
      if(annual && points.slice(1).some((z,i)=>day(z.end)+1!==day(points[i].start))) reason="missing_intervening_fy";
      if(!annual && Math.abs(length(x)-length(y))>3) reason="duration_mismatch";
      if(n===4 && (day(x.end)-day(y.end)<364 || day(x.end)-day(y.end)>366)) reason="fiscal_shift";
      if((trail || n===1) && day(x.start)!==day(y.end)+1) reason="gap";
      if(!reason) {
        const r=name===margin?{value:100*(x.value-y.value)}:growth(x.value,y.value,annual?n:1,calc.startsWith("cagr"));
        reason=r.reason||null; value=r.value;
      }
    }
    const end=h.periods[0],unit=name===margin?(n?"percentage_points":"ratio"):n?"ratio":"USD";
    for(const [j,k] of keys.entries()) windows[name+"/"+k]=[points[j].start??null,h.periods[indices[j]]??null];
    metrics.push({key:[cik,kind,end,name,calc,vintage,formula],cik,period_type:kind,start_date:x.start??null,
      period_end:end,end_date:end,metric:name,calculation:calc,as_of:vintage,formula_version:formula,
      input_ids:[...new Set(points.flatMap(p=>p.ids))],windows:keys.map(k=>name+"/"+k),currency:"USD",unit,
      status:reason?"held":"source_review",review_value:reason?null:Number(value.toFixed(12)),reason,
      value:null,exportable:false});
  }
  for(const name of [oc,cap,fcf,margin]) {
    emit(name,"annual","actual");emit(name,"annual","yoy",1);
    emit(name,"quarterly","actual");emit(name,"quarterly","qoq",1);emit(name,"quarterly","yoy",4);
    if(name!==margin) {
      emit(name,"ttm","actual");emit(name,"ttm","yoy",4);
      for(const n of [1,3,5]) emit(name,"annual","cagr_"+n+"y",n);
    }
  }
  return {cik,metrics,evidence,windows};
}
export function calculate(d,cache){
  const b=correct(issuer(d,cache),d,version), bridges={};
  for(const row of b.metrics){
    if(row.reason || row.period_type!=="ttm")continue;
    const names=row.metric==="free_cash_flow"?["operating_cash_flow","capital_expenditure"]:[row.metric];
    const amounts=[];
    row.bridge_ids=[];
    let hold=null;
    for(const start of row.calculation==="actual"?[0]:[0,4]){
      const parts=names.map(name=>{
        const key=name+"/"+start;
        row.bridge_ids.push(key);
        const part=bridges[key]??=bridge(b,d,name,start);
        ok(part.ids.every(id=>row.input_ids.includes(id)),"bridge provenance");
        return part;
      });
      hold??=parts.find(p=>p.reason)?.reason??null;
      if(hold)break;
      if(parts.length===2 && parts[0].ids.map(id=>b.evidence[id].accession).join()!==
        parts[1].ids.map(id=>b.evidence[id].accession).join()){
        hold="bridge_accession_mismatch";
        break;
      }
      amounts.push(parts[0].amount-(parts[1]?.amount??0));
    }
    if(hold)Object.assign(row,{status:"held",review_value:null,reason:hold});
    else {
      const value=amounts.length===1?amounts[0]:amounts[0]/amounts[1]-1;
      ok(Number(value.toFixed(12))===row.review_value,"bridge result");
    }
  }
  return {...b,bridges};
}
export function prepare(io) {
  const issuers=[],quarantined=[],census=[];
  ok(files.length===67 && facts.length===67 && new Set(facts.map(x=>x[0])).size===67,"denominator");
  for(const [i,file] of files.entries()){
    const raw=io.read("CapitalSignal/data/fundamentals/read_projection/"+file);
    ok(io.sha(raw)===file.slice(11,-5),"projection digest");
    const d=JSON.parse(io.text(raw));
    ok(d.issuer.cik===file.slice(0,10) && d.as_of===vintage && d.generation.normalization_version==="3.0"
      && d.generation.source_revision==="a2b617cdfd686b9ca6730324fb89acb01d715962","generation");
    const [cik,,packed,decoded]=facts[i];
    const gzip=io.read("CapitalSignal/data/fundamentals/companyfacts/"+cik+".json.gz");
    ok(io.sha(gzip)===packed,"cache digest");
    const json=io.unpack(gzip);
    ok(io.sha(json)===decoded,"cache bytes");
    const cache=JSON.parse(json);
    ok(cache.cik===cik && cik===d.issuer.cik && cache.source_url===d.issuer.companyfacts_url,"source");
    const errors=[];
    const periods=[d.views.annual.statement_history.periods,d.views.quarterly.statement_history.periods];
    const fact_count=Object.values(cache.fields).reduce((n,list)=>n+list.length,0);
    census.push({rank:i<64?i+scope.start:scope.revisit[i-64],revisit:i>=64,cik,fact_count,period_counts:periods.map(x=>x.length)});

    for(const [metric,series] of Object.entries(cache.fields)) for(const [j,r] of series.entries()){
      if(!date(r.filed) || r.filed<=vintage && (!date(r.end) || r.end>r.filed || (r.start && (!date(r.start)||r.start>r.end))))
        errors.push({metric,ordinal:j+1,accession:r.accn,end:r.end,filed:r.filed});
    }
    if(errors.length){
      quarantined.push({cik,errors,reason:"invalid_period_chronology",admitted:0,exportable:false});
      continue;
    }
    if(periods.some(xs=>!xs.length || xs.length>8 || xs.some((s,i)=>!date(s) || s>vintage || i && s>=xs[i-1]))){
      quarantined.push({cik,periods,reason:"incomplete_or_invalid_period_axis",admitted:0,exportable:false});
      continue;
    }
    // A stale 20-F-only axis can look like a quarterly series of year ends.
    if(periods[1][0]<"2026-01-01" || !d.views.quarterly.statement_history.sources.some(t=>t[2]==="10-Q")){
      quarantined.push({cik,periods,reason:"no_current_us_quarter",admitted:0,exportable:false});
      continue;
    }
    const b=calculate(d,cache);
    for(const row of b.metrics) {
      ok(row.value===null && !row.exportable && (row.review_value===null)===!!row.reason,"leak");
      if(!row.reason) for(const id of row.input_ids){
        const s=b.evidence[id],r=cache.fields[s.cache_metric][s.cache_ordinal-1];
        ok(visible(r) && !s.conflict && !s.revenueRivals.length,"unsafe source");
      }
    }
    issuers.push(b);
  }
  return {revision,version,vintage,scope,census,files,facts,catalog:{...catalog,
    history:"Evaluate only real available periods. CAGR needs n + 1 annual anchors, TTM needs four quarters and TTM YoY eight. Missing windows stay null.",
    source:"Index 9 overrides issuer URL. No non-Companyfacts exact mappings. Frame only from cache.",
    bridge:"Prior FY plus current YTD less corresponding prior YTD or full FY. Require strip equality, period alignment and matched cash/capex accessions.",
    vintage:"10-K/Q or amendment filed no later than the pinned cutoff, valid duration, us-gaap USD and accession. Hold other forms, conflicting revenue definitions or later available inconsistent comparatives."},
    issuers,quarantined,admitted:0,approved:false,exportable:false};
}
