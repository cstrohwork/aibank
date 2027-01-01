// Node 22+ offline. Replay via test_us_cash_scope124.mjs on the pinned main checkout.
// Rank changed existing companyfacts paths against bd10b4d7 by signed gzip byte delta descending, then CIK.
import {catalog} from "./us_cash_strip_scope121.mjs";
import {calculate as prior,visible} from "./us_cash_vintage_scope122.mjs";
import {correct} from "./us_lineage_scope123.mjs";
export {visible};
const revision="1edbaf68431d974459da8277c0627fe8f55ffbef",version="cs227.us.cash.124.1",vintage="2026-12-23";
const scope={start:658,end:721,denominator:1872,previous:"bd10b4d7f3c49802578bc91b79818fafb7e97119",
  baseline:"b5457adbec3a48f4549bc3f2c39a6ebd20a67135",current:"fc12aa5c610192395cdedbc364d8cda94f6427a1",
  projection:"901e669be19f11fae4cf697639ca95f5a80cb7d5"};
const files=[
  "0000836157-fa36a35d8b346eeab204a8ebbe053dd6ff9e77396f3671639122416d2c559fde.json",
  "0000844965-a2a0cf79862ab300ccdae2b8b8c5d1434ef92114fd456b2d2e13c5e55c7f0d31.json",
  "0000846617-a26cd5656ae081893135fa498efb4b5b4baa421f71987ece081fe06ed6411263.json",
  "0000849395-264e60987c7bab33bac2f8074612a1be87d1b38a2bb914c0121ff5914165c664.json",
  "0000849399-d1f6edba3e682edd141fd4a71d08166c4e891bfebfea3015f796e9cc3c5439a3.json",
  "0000850141-94ec5dc2b5331abbbec46eb7a99689d3c69a7f8edc09bd4c70943ba42a52129f.json",
  "0000850429-7db1662806caed68b6a78f7e108eadd5067ea041b3850bfda50aa98d4bc80213.json",
  "0000851310-b9e2bafca4f095c39c3e460415dfb776a6f73dd29ada4e252f154c370e6756de.json",
  "0000853816-9d60813c94ea193e5fae4d3ac2bd3d7ae9e2954716d5fab3e20b018d581fc8b9.json",
  "0000859070-56751cc6b00bf2b9cf715b862db655abe4ff9844a5c4cccdc1facac6925048f4.json",
  "0000860413-b83d31df0e7dbf2262e4209585ba26eaf5b2b04d8cf62e584254dc89767d205d.json",
  "0000860546-f9583be81a41813d1637a0383e94454676099af80129c791d86def845df63a04.json",
  "0000860731-07acba2c69551678416f451be4ca7d2eeed66abb95bf9e9b447a9a8aad2c5160.json",
  "0000860748-fe90a3c2d7c0c640860358ad624475f7d3a3e39d4f77d18b1c175ea05371aa6b.json",
  "0000861459-a14972a268f63d4e732e194a22250476a10b6a42d210b53cd1831eb4ed298f14.json",
  "0000861884-3c9a4d21ece40274d55ccb7ffb9fe31d16409b69e7a7c19d6e4f4403fa042b8e.json",
  "0000862831-f87abffa707446a920e3a488496e56f039ceafc851a0e6165fcf1461395116c4.json",
  "0000866291-48598c2e1155f30cc2203f40d4b0087761d2ac1e8931b86a2ee9aef5e54c1605.json",
  "0000866374-5426152922285ab4c774c0e44af845c3e508d7c848134fdef66fe7b5a838e620.json",
  "0000868671-8c5183e0d0909e7ac5e3b2a784488f242ef36162cedcd725da96b65c17551cc0.json",
  "0000868857-af339c84b577a69e20d4f7890a437850abcbf7c35c455689ea2da6df72e7652f.json",
  "0000871763-9bfaca558ab85808d8e2f99bb056089151bcbb38ba3de20d3b3329b0a453bd9e.json",
  "0000873860-584cbaff21de7cf75ed33b75d46bbcd1fc51d2fc53fb27e9d18f6159fc248c24.json",
  "0000874716-d72807dcaabd0b32ea1625566e971ca7ee544f45730b56f97765a422b8810b3b.json",
  "0000875357-4280aaa1c2a8f96ad362f4ab569757ddfc49432fb6641733fb6e5edfbabb50bd.json",
  "0000876437-3ee57d76320e2aa3e543e7954f4fb72416a7ab8e0ecd91e47da98857c216fb14.json",
  "0000876523-4c7722d7fc347669ca4ef4864ccd32a50bd31e1cfd5ef59fbcfe28d6e1d4132c.json",
  "0000876883-6479b70e2868fa728ce7d14c3301a111eee62dd73798b9711f3e45e2be87cb7d.json",
  "0000878927-00024721e896df769fdee20908abd600fab010175546bb3593200308e3e69d1d.json",
  "0000879101-6e9178c1cb631d95e472c69369d69ae8a8830d1c1cbb2cc01a86fa73aec7d436.json",
  "0000879526-ee22d3167364001f33db3efd9a8a82632ed0676a7cd54ff45095927baf80ae9d.json",
  "0000879585-53981dfd422f8fa46e2fe3607afd4af44cbb96455525f7d4b84c329cf514717c.json",
  "0000882095-18afcfb84d9da3cf1d2e10c5590e7aee378d699ce8330610621bf9c2c802578a.json",
  "0000882796-13daef48d40ebfe472c826d87b0cbfa42423b807ab71e9b7fd3cba19fe30593d.json",
  "0000884144-feacd8bcb4cb264a8cd8e15adc6624852170793e2a05c9dfdb0bd4b0ef399f80.json",
  "0000884624-26dbfde215d8c2ab2773a6c61ddf9c656893e7bc4cf376d4f0cfb7d114d83d51.json",
  "0000884887-c6376888a93352eb0cea77841f97a6a74aabf7cb6c0d6a261f5aae10966f50e7.json",
  "0000885725-295dd5c2010f6fca94f972838fba93e0341968ad42767bd144a1cbf757dda82e.json",
  "0000886128-7319fa11f0c429d2d043d44c176161025e5c7a36ef688430fd29661b6290f24f.json",
  "0000886744-a3894881bf37fe3ce9d332cd4ccca347ee9b8877f9c1e0590ed9b0cb727cc75a.json",
  "0000887596-32ca3c7d3aff85118a2d5387f7cbefc8847b1e5bb44d0f05c6ea6ce3f3059764.json",
  "0000887936-5996cbbddca5cb3fa384e95970e46a5dc093518575dbd0ecf3bb87dcb314386c.json",
  "0000888491-f3b341f952540456fbce67bf5dd3b873279c9dfb9659833376baec5da8479d0d.json",
  "0000890541-44cfd7d3bccb4aac2f5d7bd4044e2ce14474c3ca9ec9acb68bb4aebcbfbb6896.json",
  "0000890564-8fc7a43679473fe742c9ffc5881a2559757df0b97c2eebacfc35eb4f43067598.json",
  "0000893538-6afb058e4528f566d45b9974623fc258d6b75908591ac2ebbfef7c3b14f3bc7a.json",
  "0000894405-487e92c3b1cd32c8fae9beafee7b88568a8173302896c641a0e21f39f7132d21.json",
  "0000895126-fdc4c56a2893631e5ed3a285f564469f3fb8bc81ebe346192c91d85467a3fe27.json",
  "0000895421-887d777f3c8e6b89c92b24a7b1d9c8415203718fa4f7b1a6d6989d27da11ee36.json",
  "0000895447-aada5ac4fc53b6891d619e7aad9f178b071ebbd650b966a48d7a4d7546a94f1e.json",
  "0000896156-5cd09bb7f2f65519cd34e4fcfa7982549d9ec2ab0020e741cec0d87cb6bfcb1f.json",
  "0000896264-5d251e2a2816988ed4a1739d19dcc62bba6a8e57b5e03c18cb761a5eae78dba4.json",
  "0000896622-c84c1224111502fc0cb8df6b7604545ad5d8ea0f5fad713873a8a6ab9cd96439.json",
  "0000898293-68e0bed295a75c602427229dc04c1956051d9181b8630fb6c2b8e7d1b8b811e6.json",
  "0000899629-709f376be2e9950dda23fe72cdf3c6a3b565b2d22f802e7ef12c4dbdeadbce2f.json",
  "0000899751-84ae03a343d1d3a7c86ea10af6f23a5f9ef094cf8eba2c61a1b4fe58aa80908a.json",
  "0000899923-d21c997435dbb08eedbbafb3ac47afa8c103a9d5bc87125ccb6e7cec9b7eb3f0.json",
  "0000903419-cf60ddbd346eb61516fc2dc71aac44af4b0619507a331b3db9f0069f4ccd9c73.json",
  "0000906345-a553f8c0b96e482d7169f3cf67950396172b495ed757c8b80d8ba5cefe2d3432.json",
  "0000907254-11df2dbdabd2f7d9e25b5880b81259accef1d64f981e55c5b70f6f7721761daa.json",
  "0000907654-524773ffb7ac402fdd955b0f984063ba27220985d60325828dd6932c3d8ff6f1.json",
  "0000908255-12a0d8971c3d431409c90d3cf08e9f7c823449f4597cee3d340ad2e114a41727.json",
  "0000908315-e6b5df5784ae469562fc1d15ead9c4f91165ed084675f205059af2535f889c8f.json",
  "0000908937-cac3bee174cbea80d11dec529eaa1af8394cc8d3b3f3b0580ff7d94d684e8b4d.json"
];
const facts=[
  ["0000836157","637aed8d3c542a8ca2f7cb5e96d46e4895b45399","e501483277e5a19a34df71045e8d550eb23af7d619a19a701e30461fac12a51b","eaa1ee57ab58031c2d7438053c7672f3f55134e462dec83144292ada53b2aa62"],
  ["0000844965","a2e8ef507aa7d217aece12e59fa2305a7b790eb1","6b98b3294832a266cfcd62ec11543fed89a2d0b668dfa18dc9a5eadc5cd9e0da","78de2a6b301ca76759c18004f02b209afda77febc47bb3176515847aa10f783f"],
  ["0000846617","48121abbd329dab7902dd62b6705fc361b6dcc64","4cfd8cc31b028ec9f7a460200a0df1923c9f0ed666f90bb063444f9b7596b12a","6a3657ca18aa3795e003e85023e2ac0df5719c8b4d95b8f7dccf9a79244436bf"],
  ["0000849395","0e3c04c1be5b1fa525c31a927bf22a5a69c9bcfa","58a6c90f0d9e99981286b55ed46269f8c9cd035d361adc56a6fd363bf39342f3","aafd6630a639eaabc7657d50eef9498c7b379c014be1f450a0a4d2df6a2c02e9"],
  ["0000849399","372efc9170ff9e4d0127777175089c2484578537","0e2e9b8e84ed3153c53fa83c9c12ab3fbc6f1a731c84a34925ccf0e89aac9848","001347eb7c02d60a7055cc985c60cec78f9fd212898f53e295cf60cec7505102"],
  ["0000850141","bcc5f49dcb53a93ac74a37c795921b890724cd3c","abe6ab8ab754221bac97beb8c8a8c0b01a5d6d1ec6c62065a41a6cd71ccec1a2","62dee876ef795e325c45a6df28422605683e385937b012b6072d8f4252f85215"],
  ["0000850429","8b87133e66797b09d4f49568a0dd0bdfeadb0908","fc4adb3853e58b42d2957aa097923954d38473d3234c514bee3c795e3b109bd4","a1caf418490aa4dc99709a3341ab7cd82a784c9572fbe5788be118f24ab3bd0d"],
  ["0000851310","bd8130a3b162a030d28743138688879e57dab64c","282d8a545a48dd7f188e78f766bf9781a7feea614a3db96c5b7928facc5abc30","16b746423c5f2aa6bbed3ea8acd7a2eec283c2098bb33ecf18158ff4b87e39fc"],
  ["0000853816","9fd3dff2c00e49a58e3aa6b3c79034282b62e955","523f8c21e3622184ab3728d49af41c5f6d537140484a9515fceb0647b034b6cb","28e658ab9738013d8cfdb4107d5bf21c90ad975e6438ae7088b45e7970f5b763"],
  ["0000859070","b7ea6c9a3fb636f12c1f0ec0d2d267a0519702eb","45c008507ff4ad1e866f5780b904b43d43aaf2406e0b39e58e4644976ec4cabc","748093bd9bce6d747900d5a37812ad62c50f3875de36103d7d5ed633f49f862b"],
  ["0000860413","55ad7c8348e92e27d66c799ef42c1bebae1f7b7e","b0ba3e497b01c4e53593fcedf15c0df4f16feb5100eb1f8b1ae6d0c9a5c84e96","8c9519889c794ce02a31d94f204c5478a0abd20c04885d977d0d3adb8541e843"],
  ["0000860546","685b124624bf2f88cdbd159fd1f0c0013895982d","57bc3746ca729959a5ffffbeb1cbebd4991b940e8d9d49c25229a21cf2a7a200","41978d572b02ce9679cfff598e101dc00a3c832923798254c904fad40e2a8e97"],
  ["0000860731","75c2e43902d0496f5b7a7a59395178ac626a9b24","c039ab91c2736842a55a9633e03913060b7b7bb607dbcf11bed0c7aa1bcebf3e","3a1db127cf8ab9561a83d7eda662a7f49bf14b2c00e9acb0c62393aca4a96036"],
  ["0000860748","547468e2ccbb73b85ff81b20a0a5c8286dd8bde7","019f72a52d5d638016a2d22e2f9dbf5759b921f4d7c03df330218b41f839b62a","c7dc673b4d17d031c3484b9d5821319d4d4ca111d49e0a948c6c71955ef1ad14"],
  ["0000861459","3f70a34678826dfe4df2759959e85c04b8b26dab","e781797323b46998f5a6e6d2f0fa25251ea4a98fbfb8a5490e60d8ad6c03d48b","a1d090e5b2a813162ef61a2e4d04cae8e14180c2c8a01509700a040209296b20"],
  ["0000861884","e6a61d846f68c1aa898f3be78c4fc430a52b051f","7f3bf7208a1e14c47c92fa91d3c6db3ca20d7da1844eb43d3b814d477027b8f1","00022bf3117ae1db0508d08af430f8525b5e391a983b297059377c19f182a240"],
  ["0000862831","f613b9a14d9928f6447769fe3cc12de1d3777359","a13b7ed66ad1de495fcdad812d89107e9bb161d774f35232cb9212ab04d3f17d","b15d2604de5b3dc2845a95ec75d752158d824b561f0d0d9fe1eba3728c613278"],
  ["0000866291","1e59535180fcdf3069268af6126c8c69e9b759c4","1f1a92185d0bffab1f0099e7eba4c130292aeabfdfa8c46008cd34a23f4b3242","4bdd88dfabcd842a5e128ea61ce705899f32b3ddaf2b35ceadc874dcf53599d2"],
  ["0000866374","2d2245191c5dfabeba69917c1e0504626d03ae70","3b20a590d39935d7da860a8c3c6a61db0e90f54104a8e3dc8019d541c3ebebe9","21d565042f31b3909fc2f354d43b25cc478520379735fa5cd357af71f2590749"],
  ["0000868671","32076478d41a7777b1fe3207b2ce035b37d2a4ae","0da68847069956de300f7bd206fe6d4d78849b79d4e58942e102586e318a4248","c7792b00258482b61d014417af3648efee8664f5ee4df600173126988425b2f7"],
  ["0000868857","8bea779b6e34e9010b2b44a747776295bfe6279f","0750d7d463ccd2497b8e0fa5a1ca75ce0d52f69c93d374215591ca38c3ee8a67","6c6f73fe42d5477ac7796bbad7d2966f065068352325434088455b73c4f59841"],
  ["0000871763","9e4a571cd25519e81cee1aa7baf916ad59495d7c","2c3d7e08f863705554e8620167dda808aa76519fda3d36c57a8e1eff99c69b7c","ef8d123d8a7ef8320f66218c2bee8dcdee1e79f3764c7fb9c8fde6cacbe33af4"],
  ["0000873860","1069c48cee7266ae227ca3535fa46fb947cc8605","7790e04f73747abfac9095902f31b4d4366f3b4889db290c23409fbf2e954733","98bb43d5483c3517ad199435592aa038ba78fa09891a6e9bba280e932d556c14"],
  ["0000874716","7af385e4e27aaf2734ffb45af6e28604f17136df","40f98da6b45f642e76086c6f1346d3dd7801aa0e68bd63a0b373d60c20489b46","c56b1b727951edc927924d8ccb4d6023ff4d69be19dfa07de7f3e77d0bb60e69"],
  ["0000875357","e464fb43d7ea17bca4c41b294333a684074ad0c5","d4c636e69c3a1beec83adbb9041b5e26972f09f6c0dd7b32bf3176c0da4a76cb","da0e6e77816a83677a4552c648e5e98cfbd38c5c4166ee2b767fc5dc49645ae5"],
  ["0000876437","5db38c0c71350ee288940d44a50ffb2363af46e3","650ed674472f0347328edc1b041f4a4f24717de9aa09e8d677d2e01331191e9e","8c278a289b7e16f1f06a339a65c24f0f827eb139be62f13be6f367b2b2d4bb48"],
  ["0000876523","90f69aaf6c1cb0b2d5fe0a9ab0914b4e6489bea4","5bafda393cc0f88e567aa16a0f2257f7d53b288dd7d4dfdd642a32f3786f0337","8a750ab13e94f1be2790294a3f46d048296bcb75dbe2d7cfa860b9613fda5dca"],
  ["0000876883","c45ea9f622470a33e6ff675735701b7268cb6683","72f88509d82eb192434c70d9b63d62931527e1dd2d0da38eb9c0e7841aa0c8cf","a14e88cd6f99f000c0b02137d8860484ea58f05cbbfb19d60484de2331ec96e0"],
  ["0000878927","7a36860bd04bcb965aeff36bc466db436701db8b","b7a9f9f97063fcf0f2ca311952ba23580f4ebf3b51d4567074e977e1785fe4b0","00bb732d5b4eeca6a2f231bd0a2dc23e0fcadf53c2f8191811731350af3eb660"],
  ["0000879101","37b2c0793a4490a1d5fa1f89d7cf6d46e7c3fa3d","19eb6e481f801bf2fb2458159f99758f8805198adecdc58aeb4dbda9eb5a6339","c123138a85e79d75370e61b525367c31e8d1ed8221bcf6300e0edb864e4e892e"],
  ["0000879526","923dac82db8d886971f927efa3066ba8f75d0c80","cf813814a4c637d29977d5fbe613ae9c16db06cb6cf70e260b6b447826c5640b","1bd28605a92a4a0fe2d03fb421ec4fa6c20efdde95849584ef2cfc28f3bda358"],
  ["0000879585","22c61cc8fb163442454699a7a640d3d719cbd8d0","a616f7c86e3c70a1798e2ec8832d653ca071e7255278c9e2d61b8be58f512ae5","3f00ca1eb30eb7c77ba04e681f6438b96da5776eadbb55d4357d5e96204138bb"],
  ["0000882095","eb1b630871beec53b9bac4df538fc67b3ac19b4e","f20ac3ed06b024a8049c22c8530df51daebd8efed3761e28e5e31176d0f675bb","58bdeaac48af7d6d8b5f77ff6f54c12089ad0573f74ad60bc1beaaab8c61a15b"],
  ["0000882796","b307198927b1a8d4f7509c4b9e9ad173e23fcd2a","75a2310229a90a01516efea55418d97fa05e928a21d422222a3c44bb84da7dbb","9e64f6842dc6cface9b90c7fc8555c7c91089e00d8cb9d87861e1b5cdf3b34df"],
  ["0000884144","79ec8026ebbad069482d34cd0526aa3f8bf8ce03","48e18d3889b7b057e57691228ceadc4e61454d9cb4e8e0c1ea53c56919920528","8c0f5942974c32271fac2678e8fed4c772811d8a9fce2bf744f4e4b0d85d6842"],
  ["0000884624","bb0d2daac467eba17cfbb03373b073084456d5f9","b60dc6d8e89ca1b67f2a2662c292bca8ed62d8daadf7dab63b8b117d87f995fb","70bba16c51da0ea16b42019e3cb5e1db0e13e63dcee6bfb7dffbbec9a4a3da78"],
  ["0000884887","99418eb902d09fe83833273528fd2c3ecfca6530","a9fbdd69523324ad7e3f3e9050b022dbad63f08000abcab66c99f86196faa3f5","fa27cccbdfab0da334cb1ebdca33c2a9fca23d5a7c56b2f4815b19d51808d000"],
  ["0000885725","0584ac5bfd5cbc61745508cf9d71ec1f24861331","645f46567f9bbed63c2d3586fb85b5231f73005f531fd0ff4c853c8c2962029a","1c36bebf233f568fa0b9a3ec36bd90cd01161e33cbf1609f0cc4c288eb3a5466"],
  ["0000886128","6d3af0162ef7b1a1b006d4d986e709cb6fd0185b","b83dec8750a143fd5201bb94e639e5e39c85e92da4e8485e5f9461a0d5e9cc13","2211df9e2ef446ee271073ea44bbb1ab44a52855a24f60cac5d665a0c45e5aaa"],
  ["0000886744","bfb353514cd9e4d1d1617dd046cb4c4b5f97cb11","b3e5df46296634049343396e01e276d511500b0f55059ee8c4e234b068d0dcf7","f5cd0dd610621354d6c9f345f1ec04e185088bdd33c1ac6a49647b787977cb5c"],
  ["0000887596","3801544a57303ac78f5ec0f06937802ab3c4b6ad","3119018e7b386ce52bfe481aebe2709a36c032f5cb3719dde048bb03ec029ed3","fb44dd8255ebf8a773d9c3578e3739deb2cb75c65d41ca977fe0688d8cbab317"],
  ["0000887936","4e5507454eaab38bc0960522ced45c2e6ed32988","b1f9a2a7d98b04828dd6bccefe8d725ab99de12a0c8e2828a946ad8c26c86463","0bc0f88e1f22ba40356903384029f8e68ab518c5d0265c979a06f3d04c014e7b"],
  ["0000888491","7e90d19deb1af32f7529459ef997ec03150b8e13","ca1aa5ddbe49c5e58ece4eb4e5fcf63a3383f18c0566160cd4f3efd940ec6a41","8f7d93237c6d1c04fdd838d0af11bef8e29917181a3491f9645da289e023ae6b"],
  ["0000890541","acce70db872e6255642d197321abba101e7d4bce","f2c2bc4fc43f063814fac07db5101ebea5ab358061d7baa154efdba84785996e","9133ab0e0211a2f7afb265f74f75d5e3c8ef3a81a460f2d826dc1dc02940ee41"],
  ["0000890564","e4038b5e8dcf9b9dcb0443322e5cb5f970325859","a9b8c77a4fca7e62649ecbeb05bf27b7ca496174d582a79756bd51b4c1d1d577","71ffb06765fb377a57a09df59557103114249c6a33ea364caa2ecf35aa058bdf"],
  ["0000893538","7da891d8f034900a0fa2f7580a076eef06f50f3f","8ec00fec2a49e4e55769497c1e1ef18ff31a92dcbe6b5eb2172783c6f1fcef94","00e4688c13dbbdaede044d68ee2a8aa2043b988c24ce687f706dc99043f32aab"],
  ["0000894405","b7c5221018b9168ed1e8b7e068a766049ba6e1ad","31646637bffed94228bff92db83155468832fb7a464bcdbf9a8b1b5c3e82ad88","67b989425ed4a0957f49952e74e399f1c1b2a0550e5bfc3790ab72b2fe00623e"],
  ["0000895126","91027feb400a3cee5a8f1eef0fff71c767748ab4","7b347ef1200ab5fb113543a924250d86a78522b8731e6244834e41fcce96d1fb","f509fe4df1f8b31b7a35a8fcf7093ca22e3c706180cb8a361b2ff2477304b984"],
  ["0000895421","0a19bd155fd2f4c6f379abf208a5f27f90da1c9d","3dc8483c827d672edefb4d8b2f05f2db24a22d8569c285d0f81c25f4d8fd839a","ce0bd6a42a9638d6d7f235bbc8ea9d5321bda31aaa106bdd1f8bede937832787"],
  ["0000895447","fb00a7bb3cc98985c186da1da358e4e04be45230","fa73d49b25ddd670ff051d24b318d033f928bad89954511e21057f09334dfe46","7a1fad1a485de951e85c8be94f760f9670eb14b863a2d2ff497c097835418d41"],
  ["0000896156","11ce7d4e7e0efd9f588b3bdf948b232097428eb3","ffb75a332533a7d60e8298b28ae848a464c3ad5409c8a2884e02d766fa570c5a","c0b11d29255ba048369b60c38a782bd118407fb88e9618e3f2bdef9ddfe44c9f"],
  ["0000896264","81f41363863ebad16765284f191c3015f9678121","699233544db5a851e1ee060979b6720f36855e44ac1639b598a234e46cb89827","71ed047bfe4f38f6a7db87afe97ff33c10b05124640d90ef3b14d89857854866"],
  ["0000896622","212ff73fca38c8d773465fc7c35af4db070e3a57","e6790d2cb232cb20d007c55e79e641ed1f2839d854f86d44db16612b5ad0e895","e3317787234f91a37177cd533ef9ca41420893ee888e0c725ed134f7e1f9d065"],
  ["0000898293","f420cead16b21613dcfe613358b256a4a70fa57c","6441dbb0981b5d0be25e4a45337aae888417499a1a8c0020d909c23847788640","98e799311c1b3a9fd5eca0596b658a95db65945b303811422d880bfae3208964"],
  ["0000899629","859aeb7ddabfad032dab2e277c25492580bf2a95","5313423dc111198cec77a41415879090514cf4ad5c4e5682ff42258da5d8262c","b09666f675a7d65629a8bb22d59eb3facd08d04bf1a5f8a7189f8cb81d23549e"],
  ["0000899751","85f0d6031fcced4b54365b35144fb2eec591683c","57ff5ef2028d0c1de79366ff0ce2d7df06cfdbff4459b472510844fe5f20f5e0","952a0cad2a57e086547a5170a7c13250c833993ae8865fb9d4bb3f895dd2d6d1"],
  ["0000899923","f50f6aeab97dd00c745e80618ba2add91f3d0872","c6d22fd8f39be31d04c8d3672f6120751ccd83dc22af7d2f7fda033c4163d213","55a4509a3b03ac76ba4d04a3a21b076f05382bb68af40ca87dd8d344b4e5ff28"],
  ["0000903419","166c23c3cddb37f6d4feadd2dc0c8a16b2755d34","fb6f153a6cf45c8569c210d21afed82aeea1783c782e190863c51fff6ac5f43d","bae11c5498b4f422442568f63a157218c7a4f88fa4f61fecbe96e95105da0509"],
  ["0000906345","cd991cfd8484fc5f9160e1196ec3ccf59c2d9025","77c826e162c4dec4a9797bf807c34639713a3c0db19337f4eb416e16bd2c70a9","53f2c5e4ebb340d45f1b373fd2d0a796a977a0fb6dec0a52beca5af6eda91980"],
  ["0000907254","7ff270cdfc0e6240810d6769b6c4af14b58f3855","ab5d197c773990d228e23ed43ea12fb355130513b36de37940b931649d022218","cb87d94a82355cbc4bc0a445cbda0733ba780eae056373f371ebaf5cb16d7909"],
  ["0000907654","08dc002f29435dbca6362449871e07489e2a773a","3e303f840376bff3225ac106591b07c711715e487e426d09dff07bba2d8dd3b8","97fc4cb9e1efb907eee7e14b67f06b3df7ffcbe6ef675f1eeee63ebed497b8c4"],
  ["0000908255","18aa9b371dd976e8beaca798a083c7e05e775f08","c35ad64cc689b60534b69a4d3dcb3ad32ccc643207fc2a6b55d0feb86e6bf172","14190a0b30426bf69a57e13b2bbdcb091091ccbdea0efb7692a72258627d4efe"],
  ["0000908315","ceb406386dca2027d21865ccf8ff1c72303b04d2","c11884bad8b569d1453ca1e61a21d94118922c087e94913ff54ef7e76fff1e91","e1d4399253a391297f96641a4b64e3c418d699aeff69443d69e8facdfe19ea43"],
  ["0000908937","c53877ce4e85d8fad9f27dd92c0e01eafde1734a","eb210dbe919abe38fed26f8f314a44f2916c900b5838e5386ab5109bcea07a9e","436c0ee06d9d3a102924b8cd24a58dcd1b400eff493d8df0bad06c6537690e63"]
];
const ok=(x,why)=>{if(!x) throw Error(why);};
function date(s) {
  if(typeof s!=="string" || !/^\d{4}-\d\d-\d\d$/.test(s)) return false;
  const t=Date.parse(s);
  return Number.isFinite(t) && new Date(t).toISOString().slice(0,10)===s;
}

const day=x=>Date.parse(x)/86400000;
// A second calculation using only verified source IDs from the same strip.
// Require FY + current YTD - prior YTD, or a full FY at the annual boundary.
export function bridge(b,d,name,start){
  const q=d.views.quarterly.statement_history, cells=q.statements.cash_flow[name].slice(start,start+4);
  const ids=cells.map(x=>x[4].map(j=>"q/"+j));
  const anchors=ids.filter(parts=>b.evidence[parts[0]].form==="10-K");
  const fail=reason=>({reason,amount:null,ids:ids.flat()});
  if(anchors.length!==1)return fail("bridge_annual_count");
  const annual=anchors[0][0],fy=b.evidence[annual],current=ids[0][0],subtotal=ids[3][1];
  let amount=fy.value, used=[annual];
  if(annual!==current){
    if(!subtotal)return fail("bridge_missing_ytd");
    const now=b.evidence[current],before=b.evidence[subtotal];
    if(now.form!=="10-Q" || before.form!=="10-Q" || now.start_date!==cells[0][2] && ids[0].length===1 ||
       day(now.start_date)!==day(fy.end_date)+1 || before.start_date!==fy.start_date ||
       day(before.end_date)+1!==day(cells[3][2]) || now.end_date!==q.periods[start] ||
       Math.abs((day(now.end_date)-day(now.start_date))-(day(before.end_date)-day(before.start_date)))>3)
      return fail("bridge_period_mismatch");
    used.push(current,subtotal);
    amount=BigInt(fy.value)+BigInt(now.value)-BigInt(before.value);
  } else if(fy.start_date!==cells[3][2] || fy.end_date!==q.periods[start])return fail("bridge_fy_mismatch");
  const sum=cells.reduce((v,cell)=>v+BigInt(cell[0]),0n);
  if(sum!==BigInt(amount) || !Number.isSafeInteger(Number(amount)))return fail("bridge_arithmetic");
  return {ids:used,amount:Number(amount),reason:null};
}
export function calculate(d,cache){
  const b=correct(prior(d,cache),d,version), bridges={};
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
  ok(files.length===64 && facts.length===64 && new Set(facts.map(x=>x[0])).size===64,"denominator");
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
    census.push({rank:i+scope.start,cik,fact_count,period_counts:periods.map(x=>x.length)});

    for(const [metric,series] of Object.entries(cache.fields)) for(const [j,r] of series.entries()){
      if(!date(r.filed) || r.filed<=vintage && (!date(r.end) || r.end>r.filed || (r.start && (!date(r.start)||r.start>r.end))))
        errors.push({metric,ordinal:j+1,accession:r.accn,end:r.end,filed:r.filed});
    }
    if(errors.length){
      quarantined.push({cik,errors,reason:"invalid_period_chronology",admitted:0,exportable:false});
      continue;
    }
    if(periods.some(xs=>xs.length!==8 || xs.some((s,i)=>!date(s) || s>vintage || i && s>=xs[i-1]))){
      quarantined.push({cik,periods,reason:"incomplete_or_invalid_period_axis",admitted:0,exportable:false});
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
    source:"Index 9 overrides issuer URL. No non-Companyfacts exact mappings. Frame only from cache.",
    bridge:"Prior FY plus current YTD less corresponding prior YTD or full FY. Require strip equality, period alignment and matched cash/capex accessions.",
    vintage:"10-K/Q or amendment filed no later than the pinned cutoff, valid duration, us-gaap USD and accession. Hold other forms, conflicting revenue definitions or later available inconsistent comparatives."},
    issuers,quarantined,admitted:0,approved:false,exportable:false};
}
